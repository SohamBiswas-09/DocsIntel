"""OCR-noise-resilient ML classifier: Word + Char n-gram TF-IDF + Calibrated LinearSVC."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from app.core.exceptions import ServiceUnavailableError
from app.ml.classification.base import BaseClassifier
from app.ml.classification.preprocessing import clean_ocr_text
from app.ml.classification.types import ClassificationOutput, DocumentClass


class CharWordSVMClassifier(BaseClassifier):
    """Combines word + character n-grams with calibrated LinearSVC for noisy OCR text."""

    model_name = "char_word_svm"

    def __init__(
        self,
        *,
        model_version: str = "v1.0",
        c_value: float = 1.0,
        max_word_features: int = 12_000,
        max_char_features: int = 20_000,
    ) -> None:
        self.model_version = model_version
        self.hyperparameters: dict[str, Any] = {
            "C": c_value,
            "max_word_features": max_word_features,
            "max_char_features": max_char_features,
            "word_ngram_range": [1, 2],
            "char_ngram_range": [3, 5],
            "calibration": "sigmoid",
        }
        features = FeatureUnion(
            [
                (
                    "word_tfidf",
                    TfidfVectorizer(
                        analyzer="word",
                        ngram_range=(1, 2),
                        max_features=max_word_features,
                        sublinear_tf=True,
                        min_df=2,
                    ),
                ),
                (
                    "char_tfidf",
                    TfidfVectorizer(
                        analyzer="char_wb",
                        ngram_range=(3, 5),
                        max_features=max_char_features,
                        sublinear_tf=True,
                        min_df=2,
                    ),
                ),
            ]
        )
        base_svm = LinearSVC(C=c_value, class_weight="balanced", random_state=42)
        self.pipeline: Pipeline = Pipeline(
            [
                ("features", features),
                ("clf", CalibratedClassifierCV(base_svm, method="sigmoid", cv=3)),
            ]
        )

    def fit(self, texts: list[str], labels: list[str]) -> "CharWordSVMClassifier":
        cleaned = [clean_ocr_text(t) for t in texts]
        self.pipeline.fit(cleaned, labels)
        return self

    def predict(
        self,
        text: str,
        *,
        confidence_threshold: float = 0.0,
    ) -> ClassificationOutput:
        start = time.perf_counter()
        cleaned = clean_ocr_text(text)

        probs_array: np.ndarray = self.pipeline.predict_proba([cleaned])[0]
        classes: list[str] = [str(c) for c in self.pipeline.classes_]
        prob_map = {
            cls_name: round(float(prob), 4)
            for cls_name, prob in sorted(
                zip(classes, probs_array, strict=True), key=lambda x: x[1], reverse=True
            )
        }

        best_idx = int(np.argmax(probs_array))
        best_class = classes[best_idx]
        best_conf = round(float(probs_array[best_idx]), 4)

        fallback_applied = False
        if confidence_threshold > 0.0 and best_conf < confidence_threshold:
            best_class = DocumentClass.OTHER.value
            fallback_applied = True

        duration_ms = int(round((time.perf_counter() - start) * 1000))
        return ClassificationOutput(
            predicted_class=best_class,
            confidence=best_conf,
            class_probabilities=prob_map,
            model_name=self.model_name,
            model_version=self.model_version,
            explanation={
                "features": "word(1-2) + char_wb(3-5) TF-IDF",
                "fallback_to_other": fallback_applied,
            },
            processing_time_ms=duration_ms,
        )

    def save(self, artifact_dir: str | Path) -> Path:
        target = Path(artifact_dir)
        target.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.pipeline, target / "model.joblib")
        manifest = {
            "model_name": self.model_name,
            "model_version": self.model_version,
            "classes": [str(c) for c in self.pipeline.classes_],
            "hyperparameters": self.hyperparameters,
            "saved_at": datetime.now(UTC).isoformat(),
        }
        (target / "metadata.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return target

    @classmethod
    def load(cls, artifact_dir: str | Path) -> "CharWordSVMClassifier":
        target = Path(artifact_dir)
        model_file = target / "model.joblib"
        meta_file = target / "metadata.json"
        if not model_file.is_file():
            raise ServiceUnavailableError(f"Classifier artifact not found at '{model_file}'")

        metadata: dict[str, Any] = {}
        if meta_file.is_file():
            metadata = json.loads(meta_file.read_text(encoding="utf-8"))

        instance = cls(model_version=metadata.get("model_version", "v1.0"))
        instance.pipeline = joblib.load(model_file)
        if "hyperparameters" in metadata:
            instance.hyperparameters = metadata["hyperparameters"]
        return instance
