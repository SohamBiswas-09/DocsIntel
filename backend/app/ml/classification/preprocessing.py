"""Text cleaning utilities applied prior to document classification."""

import re

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE_RE = re.compile(r"\s+")


def clean_ocr_text(text: str, *, max_chars: int = 20_000) -> str:
    """Normalize OCR text by stripping control chars and collapsing excessive whitespace."""
    if not text:
        return ""
    cleaned = _CONTROL_CHARS_RE.sub(" ", text)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned[:max_chars]
