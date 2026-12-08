"""Unit tests for text cleaning, ML classifiers, persistence, and explainability."""

from pathlib import Path

import pytest

from app.core.exceptions import BadRequestError
from app.ml.classification.char_svm_classifier import CharWordSVMClassifier
from app.ml.classification.factory import get_classifier
from app.ml.classification.preprocessing import clean_ocr_text
from app.ml.classification.tfidf_classifier import TfidfLogisticClassifier


def _mini_corpus() -> tuple[list[str], list[str]]:
    texts = [
        "TAX INVOICE Vendor Acme Invoice Number INV-1001 Subtotal 5000 Tax 900 Total Due 5900",
        "COMMERCIAL INVOICE Bill To Client Invoice Date 2026-01-10 Due Date Net 30 Amount 8500",
        "INVOICE Ref INV-2042 Vendor Orion Supplies Subtotal 12000 GST 2160 Balance Payable",
        "SALES RECEIPT FreshMart Coffee x1 120 Bread x2 80 Total Paid 200 UPI Thank you",
        "POS RECEIPT Till Slip Merchant Bean Cafe Espresso 150 Cash Tendered Keep receipt",
        "RECEIPT #8821 Metro Hardware Keyboard 1299 Mouse 599 Grand Total 1898 Visa Card",
        "RESUME John Doe Email john@example.com Skills Python FastAPI PyTorch Education M.Tech",
        "CURRICULUM VITAE Jane Smith Work Experience Backend Engineer Projects ML Pipeline",
        "RESUME Candidate Skills Docker SQL React Experience Software Intern Certifications AWS",
        "CERTIFICATE OF COMPLETION This is to certify that Alice fulfilled degree B.Tech",
        "OFFICIAL ACADEMIC CERTIFICATE University Senate Degree Master of Technology Grade A+",
        "DEGREE AWARD CERTIFICATE Registration Number REG-2026 Candidate Name Bob Distinction",
    ]
    labels = [
        "invoice",
        "invoice",
        "invoice",
        "receipt",
        "receipt",
        "receipt",
        "resume",
        "resume",
        "resume",
        "certificate",
        "certificate",
        "certificate",
    ]
    return texts, labels


def test_clean_ocr_text_strips_control_chars_and_collapses_whitespace() -> None:
    raw = "Invoice\x00  No:\n\n\t INV-1042   "
    assert clean_ocr_text(raw) == "Invoice No: INV-1042"


def test_tfidf_classifier_fit_save_load_predict_and_explain(tmp_path: Path) -> None:
    texts, labels = _mini_corpus()
    model = TfidfLogisticClassifier(model_version="v0.1-test").fit(texts, labels)
    saved_dir = model.save(tmp_path / "tfidf_logreg")

    loaded = TfidfLogisticClassifier.load(saved_dir)
    out = loaded.predict("TAX INVOICE Vendor Acme Invoice Number INV-9999 Subtotal 4000")

    assert out.predicted_class == "invoice"
    assert out.model_name == "tfidf_logreg"
    assert out.model_version == "v0.1-test"
    assert abs(sum(out.class_probabilities.values()) - 1.0) < 0.02
    assert isinstance(out.explanation.get("top_contributing_terms"), list)

    # Low-confidence threshold triggers 'other' fallback
    fallback = loaded.predict("random unmatched words xyz", confidence_threshold=0.99)
    assert fallback.predicted_class == "other"
    assert fallback.explanation["fallback_to_other"] is True


def test_char_word_svm_classifier_fit_save_load_and_predict(tmp_path: Path) -> None:
    texts, labels = _mini_corpus()
    model = CharWordSVMClassifier(model_version="v0.1-test").fit(texts, labels)
    saved_dir = model.save(tmp_path / "char_word_svm")

    loaded = CharWordSVMClassifier.load(saved_dir)
    out = loaded.predict("CURRICULUM VITAE Skills Python Docker Experience Software Engineer")

    assert out.predicted_class == "resume"
    assert out.model_name == "char_word_svm"
    assert abs(sum(out.class_probabilities.values()) - 1.0) < 0.02


def test_classifier_factory_rejects_unknown_backend(tmp_path: Path) -> None:
    with pytest.raises(BadRequestError, match="Unsupported CLASSIFIER_BACKEND"):
        get_classifier("unknown_backend", str(tmp_path))
