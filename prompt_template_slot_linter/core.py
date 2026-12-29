"""Static prompt template linter for slots, delimiters, boilerplate, and JSON schema drift."""
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


PYTHON_SLOT_RE = re.compile(r"(?<!\{)\{([A-Za-z_][A-Za-z0-9_]*)(?:![rsa])?(?::[^}]*)?\}(?!\})")
MUSTACHE_SLOT_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
DOLLAR_SLOT_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
BACKTICK_IDENT_RE = re.compile(r"`([a-z][a-z0-9_]{2,})`")

ROLE_DELIMITER_PATTERNS: Tuple[Tuple[str, Any], ...] = (
    ("ROLE_HEADER", re.compile(r"(?:^|\n)\s*#{1,4}\s*(?:System|Assistant|Developer|User)\s*:", re.IGNORECASE)),
    ("CHATML_TOKEN", re.compile(r"<\|(?:im_start|im_end|system|user|assistant)\|>")),
    ("XML_ROLE_TAG", re.compile(r"</?(?:system|assistant|developer|instructions)\b[^>]*>", re.IGNORECASE)),
)

BOILERPLATE_PHRASES: Tuple[str, ...] = (
    "please kindly",
    "as an ai language model",
    "it is very important to note that",
    "make sure that you always remember to",
    "in order to accomplish this task effectively",
)


class PromptLintError(ValueError):
    """Raised when template inputs or syntax mode are invalid."""


@dataclass(frozen=True)
class SlotFinding:
    """Single lint issue detected in a prompt template."""

    code: str
    severity: str
    target: str
    message: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "code": self.code,
            "severity": self.severity,
            "target": self.target,
            "message": self.message,
        }


@dataclass(frozen=True)
class PromptLintReport:
    """Complete static analysis report for a prompt template."""

    valid: bool
    syntax: str
    used_slots: Tuple[str, ...]
    missing_declarations: Tuple[str, ...]
    unused_declarations: Tuple[str, ...]
    schema_drift_keys: Tuple[str, ...]
    boilerplate_hits: Tuple[str, ...]
    estimated_tokens: int
    findings: Tuple[SlotFinding, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "syntax": self.syntax,
            "used_slots": list(self.used_slots),
            "missing_declarations": list(self.missing_declarations),
            "unused_declarations": list(self.unused_declarations),
            "schema_drift_keys": list(self.schema_drift_keys),
            "boilerplate_hits": list(self.boilerplate_hits),
            "estimated_tokens": self.estimated_tokens,
            "findings": [f.to_dict() for f in self.findings],
        }


def _extract_slots(template: str, syntax: str) -> List[Tuple[str, int, int]]:
    if syntax == "python_format":
        # Mask escaped {{ and }} before scanning single braces
        masked = template.replace("{{", "\x00\x00").replace("}}", "\x01\x01")
        return [(m.group(1), m.start(), m.end()) for m in PYTHON_SLOT_RE.finditer(masked)]
    if syntax == "mustache":
        return [(m.group(1), m.start(), m.end()) for m in MUSTACHE_SLOT_RE.finditer(template)]
    if syntax == "dollar":
        return [(m.group(1), m.start(), m.end()) for m in DOLLAR_SLOT_RE.finditer(template)]
    raise PromptLintError(f"Unsupported template syntax '{syntax}'. Use python_format, mustache, or dollar.")


def _has_boundary_wrapper(template: str, start: int, end: int) -> bool:
    before = template[max(0, start - 24) : start]
    after = template[end : min(len(template), end + 24)]
    xml_wrapped = ("<" in before and ">" in before) and ("</" in after)
    fence_wrapped = ("```" in before and "```" in after) or ('"""' in before and '"""' in after)
    return xml_wrapped or fence_wrapped


def lint_prompt_template(
    template: str,
    declared_slots: Optional[Sequence[str]] = None,
    untrusted_slots: Optional[Sequence[str]] = None,
    output_schema: Optional[Dict[str, Any]] = None,
    syntax: str = "python_format",
) -> PromptLintReport:
    """Statically lint a prompt template for slot, delimiter, boilerplate, and schema issues."""
    if not isinstance(template, str) or not template.strip():
        raise PromptLintError("template must be a non-empty string.")

    findings: List[SlotFinding] = []
    matches = _extract_slots(template, syntax)
    used_set: Set[str] = {name for name, _, _ in matches}
    declared_set: Set[str] = set(declared_slots or [])
    untrusted_set: Set[str] = set(untrusted_slots or [])

    missing_decl = sorted(used_set - declared_set) if declared_slots is not None else []
    unused_decl = sorted(declared_set - used_set) if declared_slots is not None else []

    for name in missing_decl:
        findings.append(SlotFinding("UNDEFINED_PLACEHOLDER", "ERROR", name, f"Placeholder '{name}' is not in declared_slots."))
    for name in unused_decl:
        findings.append(SlotFinding("UNUSED_DECLARED_SLOT", "WARNING", name, f"Declared slot '{name}' is never referenced in template."))

    # Check delimiter injection risks
    for kind, pattern in ROLE_DELIMITER_PATTERNS:
        for m in pattern.finditer(template):
            findings.append(SlotFinding("RAW_ROLE_DELIMITER", "ERROR", kind, f"Raw role/control delimiter '{m.group(0).strip()}' inside prompt body."))

    for name, start, end in matches:
        if name in untrusted_set and not _has_boundary_wrapper(template, start, end):
            findings.append(
                SlotFinding(
                    "UNESCAPED_UNTRUSTED_SLOT",
                    "ERROR",
                    name,
                    f"Untrusted slot '{name}' lacks XML or fenced delimiter wrapping.",
                )
            )

    # Check boilerplate and duplicate lines
    lower_tpl = template.lower()
    boilerplate_hits: List[str] = []
    for phrase in BOILERPLATE_PHRASES:
        if phrase in lower_tpl:
            boilerplate_hits.append(phrase)
            findings.append(SlotFinding("REDUNDANT_BOILERPLATE", "WARNING", phrase, f"Verbose boilerplate phrase wastes tokens: '{phrase}'."))

    seen_lines: Set[str] = set()
    for line in template.splitlines():
        norm = line.strip()
        if len(norm) >= 24:
            if norm in seen_lines:
                findings.append(SlotFinding("DUPLICATE_INSTRUCTION_LINE", "WARNING", norm[:30], "Repeated instruction line bloats prompt."))
            seen_lines.add(norm)

    # Check schema-instruction drift
    drift_keys: List[str] = []
    if output_schema is not None:
        if not isinstance(output_schema, dict):
            raise PromptLintError("output_schema must be a JSON Schema dict.")
        props = output_schema.get("properties") or {}
        required = output_schema.get("required") or []
        prop_keys = set(props.keys()) if isinstance(props, dict) else set()
        for req_key in required:
            if req_key not in template:
                drift_keys.append(str(req_key))
                findings.append(SlotFinding("SCHEMA_REQUIRED_OMITTED", "WARNING", str(req_key), f"Required schema field '{req_key}' is not mentioned in prompt instructions."))
        for mentioned in sorted(set(BACKTICK_IDENT_RE.findall(template))):
            if prop_keys and mentioned not in prop_keys and mentioned not in used_set:
                drift_keys.append(mentioned)
                findings.append(SlotFinding("SCHEMA_UNKNOWN_FIELD_MENTIONED", "ERROR", mentioned, f"Prompt references backticked field `{mentioned}` absent from output_schema.properties."))

    has_error = any(f.severity == "ERROR" for f in findings)
    tokens = max(1, (len(template) + 3) // 4)
    return PromptLintReport(
        valid=not has_error,
        syntax=syntax,
        used_slots=tuple(sorted(used_set)),
        missing_declarations=tuple(missing_decl),
        unused_declarations=tuple(unused_decl),
        schema_drift_keys=tuple(sorted(set(drift_keys))),
        boilerplate_hits=tuple(boilerplate_hits),
        estimated_tokens=tokens,
        findings=tuple(findings),
    )
