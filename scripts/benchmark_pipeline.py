"""End-to-end performance benchmark for 1-page, 5-page, and 10-page documents.

Measures real stage latencies (PDF rendering, CV preprocessing, RapidOCR PP-OCRv4,
TF-IDF+LR classification, hybrid extraction + validation), pages/sec throughput,
and RSS memory footprint on CPU.
"""

from __future__ import annotations

import json
import platform
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import psutil
import pymupdf

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.classification.factory import get_classifier  # noqa: E402
from app.ml.extraction.registry import get_extractor  # noqa: E402
from app.ml.extraction.types import ExtractionInput, PageOCRData  # noqa: E402
from app.ml.ocr.factory import get_ocr_engine  # noqa: E402
from app.ml.preprocessing.image_preprocessor import preprocess_image  # noqa: E402
from app.ml.preprocessing.pdf_renderer import render_document_pages  # noqa: E402
from app.services.validation_service import validate_extracted_fields  # noqa: E402

INVOICE_LINES = [
    "TAX INVOICE",
    "Vendor: Acme Technologies Pvt Ltd",
    "Bill To: Rohan Verma",
    "Invoice Number: INV-2026-1042",
    "Invoice Date: 2026-11-15",
    "Due Date: 2026-12-15",
    "Subtotal: 45000.00",
    "GST Tax (18%): 8100.00",
    "Total Amount Due: INR 53100.00",
]


def build_multipage_invoice_pdf(num_pages: int) -> bytes:
    doc = pymupdf.open()
    for page_idx in range(num_pages):
        page = doc.new_page(width=595, height=842)
        y = 72
        lines = (
            INVOICE_LINES
            if page_idx == 0
            else [
                f"INVOICE ATTACHMENT - PAGE {page_idx + 1}",
                f"Reference: INV-2026-1042 | Section {page_idx + 1}",
                "Itemized Consulting Hours: 40 hrs @ 1125.00 INR",
                "Department: Cloud & ML Systems Engineering",
            ]
        )
        for line in lines:
            page.insert_text((60, y), line, fontsize=12)
            y += 24
    raw = doc.tobytes()
    doc.close()
    return raw


def benchmark_page_count(num_pages: int, ocr_engine, classifier) -> dict[str, float | int]:
    process = psutil.Process()
    pdf_bytes = build_multipage_invoice_pdf(num_pages)

    rss_before_mb = process.memory_info().rss / (1024 * 1024)
    t_total_start = time.perf_counter()

    # 1. PDF rendering
    t0 = time.perf_counter()
    rendered_pages = render_document_pages(
        data=pdf_bytes, mime_type="application/pdf", dpi=180, max_pages=num_pages
    )
    render_ms = (time.perf_counter() - t0) * 1000.0

    # 2. Preprocessing + 3. OCR
    pre_ms = 0.0
    ocr_ms = 0.0
    ocr_pages: list[PageOCRData] = []
    for rp in rendered_pages:
        tp = time.perf_counter()
        proc_img = preprocess_image(rp.image, strategy="raw")
        pre_ms += (time.perf_counter() - tp) * 1000.0

        to = time.perf_counter()
        ocr_res = ocr_engine.extract_page(proc_img, page_number=rp.page_number)
        ocr_ms += (time.perf_counter() - to) * 1000.0
        ocr_pages.append(
            PageOCRData(
                page_number=rp.page_number,
                raw_text=ocr_res.raw_text,
                tokens=[tok.to_dict() for tok in ocr_res.tokens],
            )
        )

    full_text = "\n\n".join(p.raw_text for p in ocr_pages if p.raw_text)

    # 4. Classification
    tc = time.perf_counter()
    cls_out = classifier.predict(full_text)
    cls_ms = (time.perf_counter() - tc) * 1000.0

    # 5. Extraction + Validation
    te = time.perf_counter()
    extractor = get_extractor(cls_out.predicted_class)
    ext_out = extractor.extract(
        ExtractionInput(
            document_type=cls_out.predicted_class,
            full_text=full_text,
            pages=ocr_pages,
        )
    )
    validate_extracted_fields(document_type=cls_out.predicted_class, fields=ext_out.fields)
    ext_ms = (time.perf_counter() - te) * 1000.0

    total_ms = (time.perf_counter() - t_total_start) * 1000.0
    rss_after_mb = process.memory_info().rss / (1024 * 1024)
    pages_per_sec = num_pages / (total_ms / 1000.0) if total_ms > 0 else 0.0

    return {
        "pages": num_pages,
        "pdf_size_bytes": len(pdf_bytes),
        "pdf_render_ms": round(render_ms, 2),
        "preprocess_ms": round(pre_ms, 2),
        "ocr_ms": round(ocr_ms, 2),
        "classification_ms": round(cls_ms, 2),
        "extraction_validation_ms": round(ext_ms, 2),
        "total_ms": round(total_ms, 2),
        "pages_per_second": round(pages_per_sec, 3),
        "rss_before_mb": round(rss_before_mb, 2),
        "rss_after_mb": round(rss_after_mb, 2),
        "predicted_class": cls_out.predicted_class,
        "extracted_field_count": len(ext_out.fields),
    }


def main() -> None:
    ocr_engine = get_ocr_engine("rapidocr")
    artifact_dir = REPO_ROOT / "artifacts" / "classifier"
    classifier = get_classifier("tfidf_logreg", str(artifact_dir))

    # Warm-up run so model initialization isn't attributed to the 1-page benchmark
    _ = benchmark_page_count(1, ocr_engine, classifier)

    header = (
        f"{'Pages':>5} {'Render':>9} {'Pre':>7} {'OCR':>10} {'Cls':>7} "
        f"{'Ext+Val':>9} {'Total(ms)':>10} {'Pages/s':>8} {'RSS(MB)':>9}"
    )
    print(header)
    print("-" * len(header))

    rows = []
    for num_pages in (1, 5, 10):
        res = benchmark_page_count(num_pages, ocr_engine, classifier)
        rows.append(res)
        print(
            f"{res['pages']:>5d} {res['pdf_render_ms']:>9.1f} {res['preprocess_ms']:>7.1f} "
            f"{res['ocr_ms']:>10.1f} {res['classification_ms']:>7.2f} "
            f"{res['extraction_validation_ms']:>9.2f} {res['total_ms']:>10.1f} "
            f"{res['pages_per_second']:>8.3f} {res['rss_after_mb']:>9.1f}"
        )

    report = {
        "benchmarked_at": datetime.now(UTC).isoformat(),
        "environment": {
            "os": platform.platform(),
            "python": platform.python_version(),
            "cpu_count_logical": psutil.cpu_count(logical=True),
            "ocr_engine": f"{ocr_engine.engine_name} v{ocr_engine.engine_version}",
            "classifier": f"{classifier.model_name} {classifier.model_version}",
        },
        "benchmarks": rows,
    }
    out_file = REPO_ROOT / "docs" / "performance_benchmark_results.json"
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved benchmark report to {out_file}")


if __name__ == "__main__":
    main()
