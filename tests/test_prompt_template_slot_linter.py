import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from prompt_template_slot_linter import PromptLintError, lint_prompt_template
from prompt_template_slot_linter.cli import main


class TestPromptTemplateSlotLinter(unittest.TestCase):
    def test_clean_wrapped_template_passes(self):
        tpl = (
            "Return JSON with `summary` and `status`.\n"
            "Literal JSON example: {{\"ok\": true}}\n"
            "<user_query>{query}</user_query>"
        )
        schema = {
            "type": "object",
            "required": ["summary", "status"],
            "properties": {"summary": {"type": "string"}, "status": {"type": "string"}},
        }
        report = lint_prompt_template(
            tpl,
            declared_slots=["query"],
            untrusted_slots=["query"],
            output_schema=schema,
        )
        self.assertTrue(report.valid)
        self.assertEqual(report.used_slots, ("query",))
        self.assertEqual(report.findings, ())

    def test_detects_undefined_and_unused_slots_and_mustache_syntax(self):
        report = lint_prompt_template(
            "Analyze {{doc}} with {{mode}}",
            declared_slots=["doc", "legacy_flag"],
            syntax="mustache",
        )
        self.assertFalse(report.valid)
        self.assertEqual(report.missing_declarations, ("mode",))
        self.assertEqual(report.unused_declarations, ("legacy_flag",))

    def test_detects_raw_role_delimiters_and_unwrapped_untrusted_slot(self):
        tpl = "### System:\nProcess raw text: {raw_input}"
        report = lint_prompt_template(tpl, declared_slots=["raw_input"], untrusted_slots=["raw_input"])
        codes = {f.code for f in report.findings}
        self.assertIn("RAW_ROLE_DELIMITER", codes)
        self.assertIn("UNESCAPED_UNTRUSTED_SLOT", codes)
        self.assertFalse(report.valid)

    def test_detects_boilerplate_and_duplicate_lines(self):
        tpl = (
            "Please kindly follow every single instruction below.\n"
            "Always verify output formatting carefully before replying.\n"
            "Always verify output formatting carefully before replying.\n"
        )
        report = lint_prompt_template(tpl)
        codes = {f.code for f in report.findings}
        self.assertIn("REDUNDANT_BOILERPLATE", codes)
        self.assertIn("DUPLICATE_INSTRUCTION_LINE", codes)

    def test_detects_schema_drift_and_invalid_inputs(self):
        schema = {"type": "object", "required": ["risk_score"], "properties": {"risk_score": {"type": "number"}}}
        report = lint_prompt_template("Return `legacy_score`.", output_schema=schema)
        codes = {f.code for f in report.findings}
        self.assertIn("SCHEMA_REQUIRED_OMITTED", codes)
        self.assertIn("SCHEMA_UNKNOWN_FIELD_MENTIONED", codes)
        self.assertFalse(report.valid)

        with self.assertRaises(PromptLintError):
            lint_prompt_template("   ")
        with self.assertRaises(PromptLintError):
            lint_prompt_template("hello {x}", syntax="jinja_bad")

    def test_cli_demo_and_input(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--demo", "--json"])
        self.assertEqual(rc, 0)
        demo = json.loads(buf.getvalue())
        self.assertFalse(demo["valid"])
        self.assertIn("extra_context", demo["missing_declarations"])

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "tpl.json"
            p.write_text(json.dumps({"template": "<in>{q}</in>", "declared_slots": ["q"], "untrusted_slots": ["q"]}), encoding="utf-8")
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = main(["--input", str(p), "--json"])
            self.assertEqual(rc2, 0)
            self.assertTrue(json.loads(buf2.getvalue())["valid"])
