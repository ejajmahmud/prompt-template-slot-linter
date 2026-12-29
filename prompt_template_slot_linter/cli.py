"""CLI entrypoint for prompt-template-slot-linter."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import PromptLintError, lint_prompt_template


def _demo_payload() -> Dict[str, Any]:
    return {
        "template": (
            "Please kindly analyze the request and return JSON with `summary` and `old_field`.\n"
            "User input: {user_input}\n"
            "Context: {extra_context}\n"
        ),
        "declared_slots": ["user_input", "unused_hint"],
        "untrusted_slots": ["user_input"],
        "syntax": "python_format",
        "output_schema": {
            "type": "object",
            "required": ["summary", "risk_level"],
            "properties": {"summary": {"type": "string"}, "risk_level": {"type": "string"}},
        },
    }


def _run_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    if "template" not in payload:
        raise PromptLintError("Payload must contain 'template'.")
    report = lint_prompt_template(
        template=payload["template"],
        declared_slots=payload.get("declared_slots"),
        untrusted_slots=payload.get("untrusted_slots"),
        output_schema=payload.get("output_schema"),
        syntax=payload.get("syntax", "python_format"),
    )
    return report.to_dict()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="prompt-template-slot-linter", description="Lint prompt templates for slot, delimiter, and schema drift.")
    parser.add_argument("--demo", action="store_true", help="Run built-in prompt lint demo")
    parser.add_argument("--input", type=str, help="Path to JSON prompt template payload")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    try:
        if args.demo:
            out = _run_payload(_demo_payload())
        elif args.input:
            payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
            out = _run_payload(payload)
        else:
            parser.error("Provide --input <path> or --demo")
            return 2
    except (OSError, json.JSONDecodeError, TypeError, PromptLintError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    if args.json or args.demo:
        print(json.dumps(out, indent=2))
    else:
        print(f"valid={out['valid']} findings={len(out['findings'])} tokens={out['estimated_tokens']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
