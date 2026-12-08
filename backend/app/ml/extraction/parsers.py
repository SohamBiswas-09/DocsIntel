"""Deterministic parsers for dates, amounts, currencies, emails, and phone numbers."""

import re

from dateutil import parser as date_parser

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3,5}\)?[\s.-]?)?\d{3,5}[\s.-]?\d{4}\b")
_AMOUNT_RE = re.compile(
    r"(?:USD|INR|EUR|GBP|Rs\.?|[$€£₹])?\s*"
    r"(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)"
)

_CURRENCY_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bINR\b|₹|\bRs\.?\b", re.IGNORECASE), "INR"),
    (re.compile(r"\bUSD\b|\$"), "USD"),
    (re.compile(r"\bEUR\b|€"), "EUR"),
    (re.compile(r"\bGBP\b|£"), "GBP"),
]


def parse_date(raw: str | None) -> str | None:
    """Parse a date string into ISO-8601 YYYY-MM-DD format, or return None."""
    if not raw or not raw.strip():
        return None
    cleaned = raw.strip().rstrip(".,;")
    # Guard against bare numbers being misinterpreted as dates
    if not re.search(r"[-/\s]", cleaned) or len(cleaned) < 6:
        return None
    try:
        dt = date_parser.parse(cleaned, fuzzy=True, dayfirst=False)
        if 1950 <= dt.year <= 2100:
            return dt.date().isoformat()
        return None
    except (ValueError, OverflowError, TypeError):
        return None


def parse_amount(raw: str | None) -> float | None:
    """Extract a numeric monetary amount as float, stripping currency symbols and commas."""
    if not raw:
        return None
    match = _AMOUNT_RE.search(raw.strip())
    if not match:
        return None
    num_str = match.group(1).replace(",", "")
    try:
        return round(float(num_str), 2)
    except ValueError:
        return None


def detect_currency(text: str | None) -> str | None:
    """Detect canonical ISO-4217 currency code from document text."""
    if not text:
        return None
    for pattern, code in _CURRENCY_PATTERNS:
        if pattern.search(text):
            return code
    return None


def extract_email(text: str) -> str | None:
    """Extract the first valid email address from text."""
    match = _EMAIL_RE.search(text)
    return match.group(0) if match else None


def is_valid_email(value: str | None) -> bool:
    """Check whether a string strictly matches an email pattern."""
    if not value or not isinstance(value, str):
        return False
    return bool(_EMAIL_RE.fullmatch(value.strip()))


def extract_phone(text: str) -> str | None:
    """Extract the first plausible phone number (at least 10 digits) from text."""
    for match in _PHONE_RE.finditer(text):
        candidate = match.group(0).strip()
        digits = re.sub(r"\D", "", candidate)
        if 10 <= len(digits) <= 15:
            return candidate
    return None
