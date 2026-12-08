"""Evaluate OCR accuracy and latency across preprocessing strategies.

Generates controlled synthetic clean and degraded (skewed + noisy + low-contrast)
document images with known ground-truth text, runs each OpenCV preprocessing
strategy through the configured OCREngine, and reports measured CER, WER,
confidence, and latency.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.ocr.factory import get_ocr_engine  # noqa: E402
from app.ml.preprocessing.image_preprocessor import (  # noqa: E402
    PREPROCESSING_STRATEGIES,
    preprocess_image,
)

GROUND_TRUTH_LINES = [
    "INVOICE",
    "Vendor: Acme Technologies Pvt Ltd",
    "Invoice Number: INV-2026-1042",
    "Invoice Date: 2026-11-15",
    "Due Date: 2026-12-15",
    "Subtotal: 45000.00",
    "Tax Amount: 8100.00",
    "Total Amount: 53100.00 INR",
]


def _load_font(size: int = 28) -> ImageFont.ImageFont:
    for candidate in ("arial.ttf", "DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def make_clean_invoice_image() -> np.ndarray:
    img = Image.new("RGB", (960, 640), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = _load_font(28)
    y = 50
    for line in GROUND_TRUTH_LINES:
        draw.text((60, y), line, fill=(20, 20, 20), font=font)
        y += 62
    return np.array(img, dtype=np.uint8)


def make_degraded_invoice_image(clean: np.ndarray, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    h, w = clean.shape[:2]

    # Simulate slight scan rotation (+4.5 deg)
    rot_m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), 4.5, 1.0)
    skewed = cv2.warpAffine(
        clean, rot_m, (w, h), flags=cv2.INTER_CUBIC, borderValue=(235, 235, 235)
    )

    # Lower contrast + Gaussian noise + mild blur
    low_contrast = np.clip(skewed.astype(np.float32) * 0.72 + 55.0, 0, 255)
    noise = rng.normal(0, 12.0, size=low_contrast.shape)
    noisy = np.clip(low_contrast + noise, 0, 255).astype(np.uint8)
    return cv2.GaussianBlur(noisy, (3, 3), 0.7)


def _levenshtein(seq_a: list[str] | str, seq_b: list[str] | str) -> int:
    if len(seq_a) < len(seq_b):
        seq_a, seq_b = seq_b, seq_a
    if not seq_b:
        return len(seq_a)
    prev = list(range(len(seq_b) + 1))
    for i, item_a in enumerate(seq_a, start=1):
        curr = [i]
        for j, item_b in enumerate(seq_b, start=1):
            cost = 0 if item_a == item_b else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def compute_cer(reference: str, hypothesis: str) -> float:
    ref_norm = " ".join(reference.lower().split())
    hyp_norm = " ".join(hypothesis.lower().split())
    if not ref_norm:
        return 0.0
    return round(_levenshtein(ref_norm, hyp_norm) / len(ref_norm), 4)


def compute_wer(reference: str, hypothesis: str) -> float:
    ref_words = reference.lower().split()
    hyp_words = hypothesis.lower().split()
    if not ref_words:
        return 0.0
    return round(_levenshtein(ref_words, hyp_words) / len(ref_words), 4)


def main() -> None:
    reference_text = "\n".join(GROUND_TRUTH_LINES)
    clean_img = make_clean_invoice_image()
    degraded_img = make_degraded_invoice_image(clean_img)

    engine = get_ocr_engine("rapidocr")
    # Warm-up inference so cold-start model load does not skew the first strategy
    _ = engine.extract_page(clean_img, page_number=1)

    datasets = {"synthetic_clean": clean_img, "synthetic_degraded": degraded_img}
    results: dict[str, dict[str, dict[str, float | int]]] = {}

    header = (
        f"{'Dataset':<20} {'Strategy':<16} {'CER':>8} {'WER':>8} "
        f"{'Conf':>8} {'Pre(ms)':>9} {'OCR(ms)':>9}"
    )
    print(f"Evaluating OCR Engine: {engine.engine_name} v{engine.engine_version}\n{header}")
    print("-" * 86)

    for ds_name, img in datasets.items():
        results[ds_name] = {}
        for strategy in PREPROCESSING_STRATEGIES:
            t0 = time.perf_counter()
            processed = preprocess_image(img, strategy=strategy)
            pre_ms = int(round((time.perf_counter() - t0) * 1000))

            ocr_out = engine.extract_page(processed, page_number=1)
            cer = compute_cer(reference_text, ocr_out.raw_text)
            wer = compute_wer(reference_text, ocr_out.raw_text)

            results[ds_name][strategy] = {
                "cer": cer,
                "wer": wer,
                "avg_confidence": ocr_out.avg_confidence,
                "token_count": len(ocr_out.tokens),
                "preprocess_time_ms": pre_ms,
                "ocr_time_ms": ocr_out.processing_time_ms,
            }
            print(
                f"{ds_name:<20} {strategy:<16} {cer:>8.4f} {wer:>8.4f} "
                f"{ocr_out.avg_confidence:>8.4f} {pre_ms:>9d} {ocr_out.processing_time_ms:>9d}"
            )

    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "note": "Synthetic benchmark images (clean + rotated/noisy/low-contrast)",
        "engine_name": engine.engine_name,
        "engine_version": engine.engine_version,
        "results": results,
    }
    output_path = REPO_ROOT / "docs" / "ocr_evaluation_results.json"
    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved benchmark report to {output_path}")


if __name__ == "__main__":
    main()
