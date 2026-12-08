"""Generate 4 clean synthetic sample PDFs for demos and end-to-end testing."""

from __future__ import annotations

from pathlib import Path

import pymupdf

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLES_DIR = REPO_ROOT / "data" / "samples"

SAMPLES: dict[str, list[str]] = {
    "sample_invoice.pdf": [
        "TAX INVOICE",
        "Vendor: Acme Technologies Pvt Ltd",
        "Bill To: Rohan Verma",
        "Customer Address: 42 MG Road, Bengaluru",
        "Invoice Number: INV-2026-1042",
        "Invoice Date: 2026-11-15",
        "Due Date: 2026-12-15",
        "Payment Terms: Net 30",
        "Subtotal: 45000.00",
        "GST Tax (18%): 8100.00",
        "Total Amount Due: INR 53100.00",
    ],
    "sample_receipt.pdf": [
        "Metro Hardware",
        "SALES RECEIPT #RCPT-55210",
        "Date: 2026-08-19 14:22",
        "Keyboard x1 1299.00",
        "Mouse x2 599.00",
        "Subtotal: 2497.00",
        "Tax: 124.85",
        "TOTAL PAID: 2621.85 INR",
        "Payment Method: UPI",
        "Thank you for shopping with us!",
    ],
    "sample_resume.pdf": [
        "Aarav Sharma",
        "Email: aarav.sharma@example.com | Phone: +91-9876543210 | Location: Bengaluru",
        "SUMMARY",
        "M.Tech CS student specializing in Document AI, NLP, and backend engineering.",
        "EDUCATION",
        "M.Tech Computer Science, National Institute of Technology, 2028",
        "SKILLS",
        "Python, FastAPI, PyTorch, Scikit-Learn, OpenCV, PostgreSQL, React, Docker",
        "EXPERIENCE",
        "ML Engineering Intern at Vertex Cloud Corp (2026)",
        "PROJECTS",
        "DocIntel Intelligent Document Classification & Extraction Platform",
        "CERTIFICATIONS",
        "AWS Certified Developer Associate",
    ],
    "sample_certificate.pdf": [
        "CERTIFICATE OF COMPLETION",
        "National Institute of Technology",
        "This is to certify that Meera Iyer",
        "has successfully fulfilled all requirements for the degree of",
        "Master of Technology in Computer Science",
        "Registration Number: REG-2026-44120",
        "Result / Grade: First Class with Distinction",
        "Date of Issue: 2026-06-20",
    ],
}


def write_sample_pdf(path: Path, lines: list[str]) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    y = 72
    for idx, line in enumerate(lines):
        fontsize = 16 if idx == 0 else 12
        page.insert_text((60, y), line, fontsize=fontsize)
        y += 28 if idx == 0 else 22
    doc.save(path)
    doc.close()


def main() -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    for filename, lines in SAMPLES.items():
        target = SAMPLES_DIR / filename
        write_sample_pdf(target, lines)
        print(f"Generated {target}")


if __name__ == "__main__":
    main()
