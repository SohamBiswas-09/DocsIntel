"""Evaluate field-level Precision, Recall, F1, and Exact Match across all 4 extractors.

Uses controlled synthetic labeled samples (clearly documented as synthetic) covering
invoices, receipts, resumes, and academic certificates.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.extraction.registry import get_extractor  # noqa: E402
from app.ml.extraction.types import ExtractionInput, PageOCRData  # noqa: E402

LABELED_SAMPLES: list[dict[str, Any]] = [
    {
        "id": "inv_01",
        "doc_type": "invoice",
        "text": (
            "TAX INVOICE\n"
            "Vendor: Acme Technologies Pvt Ltd\n"
            "Bill To: Rohan Verma\n"
            "Invoice Number: INV-2026-1042\n"
            "Invoice Date: 2026-11-15\n"
            "Due Date: 2026-12-15\n"
            "Payment Terms: Net 30\n"
            "Subtotal: 45000.00\n"
            "GST Tax (18%): 8100.00\n"
            "Total Amount Due: INR 53100.00\n"
        ),
        "expected": {
            "vendor_name": "Acme Technologies Pvt Ltd",
            "customer_name": "Rohan Verma",
            "invoice_number": "INV-2026-1042",
            "invoice_date": "2026-11-15",
            "due_date": "2026-12-15",
            "payment_terms": "Net 30",
            "subtotal": 45000.0,
            "tax_amount": 8100.0,
            "total_amount": 53100.0,
            "currency": "INR",
        },
    },
    {
        "id": "inv_02",
        "doc_type": "invoice",
        "text": (
            "Cascade Software Inc\n"
            "COMMERCIAL BILLING STATEMENT\n"
            "Ref No: INV-2026-8812 | Issued: 2026-07-05 | Payment Due: 2026-08-05\n"
            "Client: Priya Nair\n"
            "Net Subtotal: $2000.00 | Tax Amount: $360.00\n"
            "Balance Payable: $2360.00 USD\n"
        ),
        "expected": {
            "vendor_name": "Cascade Software Inc",
            "customer_name": "Priya Nair",
            "invoice_number": "INV-2026-8812",
            "invoice_date": "2026-07-05",
            "due_date": "2026-08-05",
            "subtotal": 2000.0,
            "tax_amount": 360.0,
            "total_amount": 2360.0,
            "currency": "USD",
        },
    },
    {
        "id": "rcpt_01",
        "doc_type": "receipt",
        "text": (
            "Metro Hardware\n"
            "SALES RECEIPT #RCPT-55210\n"
            "Date: 2026-08-19 14:22\n"
            "Keyboard x1 1299.00\n"
            "Mouse x2 599.00\n"
            "Subtotal: 2497.00\n"
            "Tax: 124.85\n"
            "TOTAL PAID: 2621.85 INR\n"
            "Payment Method: UPI\n"
        ),
        "expected": {
            "merchant_name": "Metro Hardware",
            "receipt_number": "RCPT-55210",
            "transaction_date": "2026-08-19",
            "subtotal": 2497.0,
            "tax": 124.85,
            "total_amount": 2621.85,
            "currency": "INR",
            "payment_method": "UPI",
        },
    },
    {
        "id": "res_01",
        "doc_type": "resume",
        "text": (
            "Aarav Sharma\n"
            "Email: aarav.sharma@example.com | Phone: +91-9876543210 | Location: Bengaluru\n"
            "EDUCATION\n"
            "M.Tech Computer Science, National Institute of Technology, 2028\n"
            "SKILLS\n"
            "Python, FastAPI, PyTorch, PostgreSQL\n"
            "EXPERIENCE\n"
            "ML Intern at Vertex Cloud Corp\n"
            "PROJECTS\n"
            "DocIntel Platform\n"
            "CERTIFICATIONS\n"
            "AWS Certified Developer\n"
        ),
        "expected": {
            "name": "Aarav Sharma",
            "email": "aarav.sharma@example.com",
            "phone": "+91-9876543210",
            "location": "Bengaluru",
            "skills": ["Python", "FastAPI", "PyTorch", "PostgreSQL"],
        },
    },
    {
        "id": "cert_01",
        "doc_type": "certificate",
        "text": (
            "CERTIFICATE OF COMPLETION\n"
            "National Institute of Technology\n"
            "This is to certify that Meera Iyer\n"
            "has fulfilled all requirements for the degree of\n"
            "Master of Technology in Computer Science\n"
            "Registration Number: REG-2026-44120\n"
            "Result / Grade: First Class with Distinction\n"
            "Date of Issue: 2026-06-20\n"
        ),
        "expected": {
            "candidate_name": "Meera Iyer",
            "institution": "National Institute of Technology",
            "degree": "Master of Technology in Computer Science",
            "certificate_type": "CERTIFICATE OF COMPLETION",
            "registration_number": "REG-2026-44120",
            "grade": "First Class with Distinction",
            "issue_date": "2026-06-20",
        },
    },
]


def _normalize(value: Any) -> Any:
    if isinstance(value, str):
        return " ".join(value.strip().lower().split())
    if isinstance(value, list):
        return [_normalize(v) for v in value]
    if isinstance(value, float):
        return round(value, 2)
    return value


def main() -> None:
    by_type: dict[str, dict[str, int]] = {}
    total_tp = 0
    total_fp = 0
    total_fn = 0

    for sample in LABELED_SAMPLES:
        doc_type = sample["doc_type"]
        extractor = get_extractor(doc_type)
        output = extractor.extract(
            ExtractionInput(
                document_type=doc_type,
                full_text=sample["text"],
                pages=[PageOCRData(page_number=1, raw_text=sample["text"], tokens=[])],
            )
        )
        predicted = {f.field_name: f.value for f in output.fields}
        expected = sample["expected"]

        stats = by_type.setdefault(doc_type, {"tp": 0, "fp": 0, "fn": 0})
        for key, exp_val in expected.items():
            if key in predicted and _normalize(predicted[key]) == _normalize(exp_val):
                stats["tp"] += 1
                total_tp += 1
            elif key in predicted:
                stats["fp"] += 1
                stats["fn"] += 1
                total_fp += 1
                total_fn += 1
            else:
                stats["fn"] += 1
                total_fn += 1

    print(f"{'Doc Type':<14} {'TP':>5} {'FP':>5} {'FN':>5} {'Prec':>8} {'Rec':>8} {'F1':>8}")
    print("-" * 59)

    per_type_metrics: dict[str, dict[str, float | int]] = {}
    for doc_type, s in sorted(by_type.items()):
        prec = s["tp"] / (s["tp"] + s["fp"]) if (s["tp"] + s["fp"]) else 0.0
        rec = s["tp"] / (s["tp"] + s["fn"]) if (s["tp"] + s["fn"]) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        per_type_metrics[doc_type] = {
            **s,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
        }
        print(
            f"{doc_type:<14} {s['tp']:>5d} {s['fp']:>5d} {s['fn']:>5d} "
            f"{prec:>8.4f} {rec:>8.4f} {f1:>8.4f}"
        )

    micro_prec = total_tp / (total_tp + total_fp) if (total_tp + total_fp) else 0.0
    micro_rec = total_tp / (total_tp + total_fn) if (total_tp + total_fn) else 0.0
    micro_f1 = (
        (2 * micro_prec * micro_rec / (micro_prec + micro_rec)) if (micro_prec + micro_rec) else 0.0
    )

    report = {
        "evaluated_at": datetime.now(UTC).isoformat(),
        "is_synthetic_benchmark": True,
        "sample_count": len(LABELED_SAMPLES),
        "micro_precision": round(micro_prec, 4),
        "micro_recall": round(micro_rec, 4),
        "micro_f1": round(micro_f1, 4),
        "per_document_type": per_type_metrics,
    }
    out_path = REPO_ROOT / "docs" / "extraction_evaluation_results.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nMicro F1: {micro_f1:.4f} | Saved report to {out_path}")


if __name__ == "__main__":
    main()
