"""Static analyzer for prompt templates: slots, injection delimiters, boilerplate, and schema drift."""
from .core import (
    PromptLintError,
    PromptLintReport,
    SlotFinding,
    lint_prompt_template,
)

__version__ = "0.1.0"
__all__ = [
    "PromptLintError",
    "PromptLintReport",
    "SlotFinding",
    "lint_prompt_template",
]
