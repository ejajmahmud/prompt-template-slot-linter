# Prompt Template Slot Linter ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="Prompt Template Slot Linter Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/prompt-template-slot-linter/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/prompt-template-slot-linter?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/prompt-template-slot-linter/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**Prompt Template Slot Linter** is a production-ready developer tool and connector: Statically lints prompt templates for undefined slots, injection delimiters, boilerplate, and schema drift.

---

## 🚀 Problem Statement

Production prompt templates silently break when placeholders are undeclared, untrusted user slots sit unguarded next to role delimiters, bloated filler wastes tokens, or JSON output instructions drift away from the enforced schema.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Tpl["Prompt Template + Slots + Output Schema"] --> Parser["Placeholder Extractor"]
    Parser --> Delim["Delimiter & Untrusted Slot Guard"]
    Parser --> Bloat["Boilerplate & Duplicate Line Scanner"]
    Tpl --> Drift["Schema-Instruction Drift Analyzer"]
    Delim --> Report["PromptLintReport"]
    Bloat --> Report
    Drift --> Report
```

---

## 📊 Performance Benchmarks

| Metric | Manual Prompt Review | `str.format` Runtime Check | Prompt Slot Linter | Improvement |
|---|---|---|---|---|
| Missing/Unused Slot Catch | Runtime KeyError | Only missing at call time | Static pre-deploy check | **Zero runtime KeyErrors** |
| Injection Boundary Safety | Ad-hoc inspection | Not checked | Flags bare untrusted slots & role tags | **Prevents role hijacking** |
| Schema-Prompt Alignment | Manual diffing | Ignored | Flags missing required & unknown fields | **Eliminates structured drift** |

---

## 🛠️ Installation & Quickstart

```bash
pip install prompt_template_slot_linter
```

### Python API

```python
from prompt_template_slot_linter import lint_prompt_template

tpl = "Return JSON with `summary` and `confidence` for: {user_query}"
schema = {"type": "object", "required": ["summary", "risk_score"], "properties": {"summary": {"type": "string"}, "risk_score": {"type": "number"}}}
report = lint_prompt_template(tpl, declared_slots=["user_query"], untrusted_slots=["user_query"], output_schema=schema)
print(report.valid, [f.code for f in report.findings])
```

### CLI Usage

```bash
prompt-template-slot-linter --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
