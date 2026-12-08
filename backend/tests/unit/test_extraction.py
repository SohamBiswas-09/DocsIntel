"""Unit tests for parsers, 4 document extractors, layout helpers, and validation rules."""

from app.ml.extraction.layout_utils import find_value_right_of_label
from app.ml.extraction.parsers import (
    detect_currency,
    extract_email,
    extract_phone,
    parse_amount,
    parse_date,
)
from app.ml.extraction.registry import get_extractor
from app.ml.extraction.types import ExtractedFieldItem, ExtractionInput, PageOCRData
from app.services.validation_service import assign_confidence_tier, validate_extracted_fields


def test_deterministic_parsers() -> None:
    assert parse_amount("INR 45,000.50") == 45000.5
    assert parse_amount("45000.00") == 45000.0
    assert parse_amount("$1,299") == 1299.0
    assert parse_date("2026-11-15") == "2026-11-15"
    assert parse_date("15 Nov 2026") == "2026-11-15"
    assert parse_date("not-a-date") is None
    assert detect_currency("Total: ₹ 1200") == "INR"
    assert detect_currency("Total: $49.99") == "USD"
    assert extract_email("Contact: alice.doe@example.com for details") == "alice.doe@example.com"
    assert extract_phone("Phone: +91-9876543210") == "+91-9876543210"


def test_layout_right_of_label_lookup() -> None:
    page = PageOCRData(
        page_number=1,
        raw_text="Invoice Number\nINV-7788",
        tokens=[
            {"text": "Invoice Number", "bbox": [50, 100, 180, 120], "confidence": 0.98},
            {"text": "INV-7788", "bbox": [210, 102, 310, 122], "confidence": 0.96},
        ],
    )
    found = find_value_right_of_label(r"invoice\s*number", [page])
    assert found is not None
    val, prov = found
    assert val == "INV-7788"
    assert prov.source_bbox == [210.0, 102.0, 310.0, 122.0]


def test_all_four_extractors_and_fallback_registry() -> None:
    inv = get_extractor("invoice").extract(
        ExtractionInput(
            document_type="invoice",
            full_text=(
                "TAX INVOICE\nVendor: Acme Ltd\nInvoice Number: INV-1042\n"
                "Invoice Date: 2026-11-01\nDue Date: 2026-12-01\n"
                "Subtotal: 1000.00\nTax Amount: 180.00\nTotal Amount: 1180.00 INR\n"
            ),
        )
    )
    inv_map = {f.field_name: f.value for f in inv.fields}
    assert inv_map["invoice_number"] == "INV-1042"
    assert inv_map["total_amount"] == 1180.0
    assert inv_map["currency"] == "INR"

    rcpt = get_extractor("receipt").extract(
        ExtractionInput(
            document_type="receipt",
            full_text=(
                "FreshMart\nReceipt #RCPT-900\nDate: 2026-08-10\n"
                "Keyboard x1 1299\nMouse x2 599\nSubtotal: 2497\nTax: 125\nTotal Paid: 2622 INR\n"
                "Payment Method: UPI\n"
            ),
        )
    )
    rcpt_map = {f.field_name: f.value for f in rcpt.fields}
    assert len(rcpt_map["items"]) == 2
    assert rcpt_map["items"][0]["name"] == "Keyboard"
    assert rcpt_map["total_amount"] == 2622.0

    res = get_extractor("resume").extract(
        ExtractionInput(
            document_type="resume",
            full_text=(
                "Jane Doe\nEmail: jane@example.com | Phone: +91-9988776655 | Location: Pune\n"
                "EDUCATION\nM.Tech, Example Institute, 2028\n"
                "SKILLS\nPython, FastAPI, PyTorch\n"
            ),
        )
    )
    res_map = {f.field_name: f.value for f in res.fields}
    assert res_map["email"] == "jane@example.com"
    assert res_map["education"][0]["year"] == 2028
    assert "PyTorch" in res_map["skills"]

    cert = get_extractor("certificate").extract(
        ExtractionInput(
            document_type="certificate",
            full_text=(
                "CERTIFICATE OF COMPLETION\nState University\n"
                "This is to certify that Bob Roy\n"
                "Degree: Master of Science\nRegistration Number: REG-2026-111\n"
                "Grade: Distinction\nDate of Issue: 2026-05-10\n"
            ),
        )
    )
    cert_map = {f.field_name: f.value for f in cert.fields}
    assert cert_map["candidate_name"] == "Bob Roy"
    assert cert_map["registration_number"] == "REG-2026-111"

    other = get_extractor("other").extract(ExtractionInput(document_type="other", full_text="Memo"))
    assert other.fields == []


def test_validation_service_detects_arithmetic_and_date_errors_and_tiers() -> None:
    assert assign_confidence_tier(0.95) == "high"
    assert assign_confidence_tier(0.80) == "review"
    assert assign_confidence_tier(0.55) == "manual"

    fields = [
        ExtractedFieldItem(field_name="vendor_name", value="Acme", confidence=0.95),
        ExtractedFieldItem(field_name="invoice_number", value="INV-1", confidence=0.92),
        ExtractedFieldItem(
            field_name="invoice_date",
            value="2026-12-10",
            normalized_value="2026-12-10",
            confidence=0.92,
        ),
        ExtractedFieldItem(
            field_name="due_date",
            value="2026-11-01",
            normalized_value="2026-11-01",
            confidence=0.80,
        ),
        ExtractedFieldItem(field_name="subtotal", value=1000.0, confidence=0.92),
        ExtractedFieldItem(field_name="tax_amount", value=180.0, confidence=0.92),
        ExtractedFieldItem(field_name="total_amount", value=1500.0, confidence=0.60),
    ]
    validated, missing = validate_extracted_fields(document_type="invoice", fields=fields)
    assert missing == []

    by_name = {v.item.field_name: v for v in validated}
    assert by_name["total_amount"].is_valid is False
    assert "Arithmetic mismatch" in by_name["total_amount"].validation_errors[0]
    assert by_name["total_amount"].confidence_tier == "manual"

    assert by_name["due_date"].is_valid is False
    assert "precedes invoice_date" in by_name["due_date"].validation_errors[0]
    assert by_name["due_date"].confidence_tier == "review"
