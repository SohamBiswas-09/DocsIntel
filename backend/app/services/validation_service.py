"""Deterministic post-extraction validation layer and confidence tier mapping.

Explicitly separates heuristic confidence scoring from deterministic validation rules.
"""

from dataclasses import dataclass, field
from datetime import date

from app.ml.extraction.parsers import is_valid_email
from app.ml.extraction.types import ExtractedFieldItem
from app.models.extraction import ConfidenceTier

REQUIRED_FIELDS_BY_DOC_TYPE: dict[str, tuple[str, ...]] = {
    "invoice": ("vendor_name", "invoice_number", "invoice_date", "total_amount"),
    "receipt": ("merchant_name", "total_amount"),
    "resume": ("name", "email"),
    "certificate": ("candidate_name", "institution", "degree"),
}

_DATE_FIELDS = frozenset({"invoice_date", "due_date", "transaction_date", "issue_date"})
_AMOUNT_FIELDS = frozenset({"subtotal", "tax_amount", "tax", "total_amount"})


@dataclass(frozen=True)
class ValidatedFieldResult:
    """Validated field combining heuristic confidence tier + deterministic validation status."""

    item: ExtractedFieldItem
    confidence_tier: str
    is_valid: bool
    validation_errors: list[str] = field(default_factory=list)


def assign_confidence_tier(
    confidence: float,
    *,
    high_threshold: float = 0.90,
    review_threshold: float = 0.70,
) -> str:
    """Map a heuristic confidence score to a configurable review tier."""
    if confidence >= high_threshold:
        return ConfidenceTier.HIGH.value
    if confidence >= review_threshold:
        return ConfidenceTier.REVIEW.value
    return ConfidenceTier.MANUAL.value


def _parse_iso_date(val: object) -> date | None:
    if not isinstance(val, str):
        return None
    try:
        return date.fromisoformat(val)
    except ValueError:
        return None


def validate_extracted_fields(
    *,
    document_type: str,
    fields: list[ExtractedFieldItem],
    high_threshold: float = 0.90,
    review_threshold: float = 0.70,
) -> tuple[list[ValidatedFieldResult], list[str]]:
    """Validate individual field formats, cross-field consistency, and required fields.

    Returns ``(validated_fields, missing_required_fields)``.
    """
    by_name: dict[str, ExtractedFieldItem] = {f.field_name: f for f in fields}
    errors_by_field: dict[str, list[str]] = {f.field_name: [] for f in fields}

    # 1. Per-field deterministic format validation
    for item in fields:
        errs = errors_by_field[item.field_name]
        if item.field_name == "email" and not is_valid_email(str(item.value or "")):
            errs.append("Invalid email format")

        if (
            item.field_name in _DATE_FIELDS
            and _parse_iso_date(item.normalized_value or item.value) is None
        ):
            errs.append("Invalid or unparseable date format (expected YYYY-MM-DD)")

        if item.field_name in _AMOUNT_FIELDS:
            if not isinstance(item.value, (int, float)):
                errs.append("Invalid numeric monetary amount")
            elif float(item.value) < 0:
                errs.append("Monetary amount cannot be negative")

    # 2. Cross-field rule: subtotal + tax ≈ total_amount (invoice & receipt)
    subtotal_item = by_name.get("subtotal")
    tax_item = by_name.get("tax_amount") or by_name.get("tax")
    total_item = by_name.get("total_amount")
    if (
        subtotal_item
        and tax_item
        and total_item
        and isinstance(subtotal_item.value, (int, float))
        and isinstance(tax_item.value, (int, float))
        and isinstance(total_item.value, (int, float))
    ):
        expected_total = float(subtotal_item.value) + float(tax_item.value)
        actual_total = float(total_item.value)
        tolerance = max(1.0, abs(actual_total) * 0.01)
        if abs(expected_total - actual_total) > tolerance:
            errors_by_field["total_amount"].append(
                f"Arithmetic mismatch: subtotal ({subtotal_item.value}) + "
                f"tax ({tax_item.value}) = {expected_total:.2f}, "
                f"but total_amount is {actual_total:.2f}"
            )

    # 3. Cross-field rule: due_date >= invoice_date
    inv_date = _parse_iso_date(
        (by_name["invoice_date"].normalized_value or by_name["invoice_date"].value)
        if "invoice_date" in by_name
        else None
    )
    due_date = _parse_iso_date(
        (by_name["due_date"].normalized_value or by_name["due_date"].value)
        if "due_date" in by_name
        else None
    )
    if inv_date and due_date and due_date < inv_date:
        errors_by_field["due_date"].append(
            f"due_date ({due_date.isoformat()}) precedes invoice_date ({inv_date.isoformat()})"
        )

    # 4. Missing required fields check
    required = REQUIRED_FIELDS_BY_DOC_TYPE.get(document_type.lower(), ())
    missing_required = [
        req for req in required if req not in by_name or by_name[req].value in (None, "", [])
    ]

    results = [
        ValidatedFieldResult(
            item=item,
            confidence_tier=assign_confidence_tier(
                item.confidence,
                high_threshold=high_threshold,
                review_threshold=review_threshold,
            ),
            is_valid=len(errors_by_field[item.field_name]) == 0,
            validation_errors=errors_by_field[item.field_name],
        )
        for item in fields
    ]
    return results, missing_required
