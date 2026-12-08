"""Factory for loading and caching the configured document classifier."""

from functools import lru_cache
from pathlib import Path

from app.core.exceptions import BadRequestError
from app.ml.classification.base import BaseClassifier
from app.ml.classification.char_svm_classifier import CharWordSVMClassifier
from app.ml.classification.tfidf_classifier import TfidfLogisticClassifier
from app.ml.classification.transformer_classifier import TransformerClassifier


@lru_cache(maxsize=4)
def get_classifier(backend: str, artifact_dir: str) -> BaseClassifier:
    """Load and cache a trained classifier artifact from disk."""
    normalized = backend.strip().lower()
    base_path = Path(artifact_dir)

    if normalized in {"tfidf", "tfidf_logreg"}:
        candidate = (
            base_path / "tfidf_logreg" if (base_path / "tfidf_logreg").is_dir() else base_path
        )
        return TfidfLogisticClassifier.load(candidate)
    if normalized in {"char_word_svm", "svm"}:
        candidate = (
            base_path / "char_word_svm" if (base_path / "char_word_svm").is_dir() else base_path
        )
        return CharWordSVMClassifier.load(candidate)
    if normalized == "transformer":
        candidate = base_path / "transformer" if (base_path / "transformer").is_dir() else base_path
        return TransformerClassifier.load(candidate)

    raise BadRequestError(
        f"Unsupported CLASSIFIER_BACKEND '{backend}'. "
        "Supported: tfidf_logreg, char_word_svm, transformer"
    )
