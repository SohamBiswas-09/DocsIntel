"""Baseline ML classifier: Word TF-IDF + Logistic Regression with term explainability."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.core.exceptions import ServiceUnavailableError
from app.ml.classification.base import BaseClassifier
from app.ml.classification.preprocessing import clean_ocr_text
from app.ml.classification.types import ClassificationOutput, DocumentClass


class TfidfLogisticClassifier(BaseClassifier):
    """Interpretable baseline classifier using word n-gram TF-IDF + Logistic Regression."""

    model_name = "tfidf_logreg"

    def __init__(
        self,
        *,
        model_version: str = "v1.0",
        max_features: int = 15_000,
        ngram_range: tuple[int, int] = (1, 2),
        c_value: float = 2.0,
    ) -> None:
        self.model_version = model_version
        self.hyperparameters: dict[str, Any] = {
            "max_features": max_features,
            "ngram_range": list(ngram_range),
            "C": c_value,
            "class_weight": "balanced",
        }
        self.pipeline: Pipeline = Pipeline(
            [
                (
                    "tfidf",
                    TfidfVectorizer(
                        lowercase=True,
                        ngram_range=ngram_range,
                        max_features=max_features,
                        sublinear_tf=True,
                        min_df=2,
                    ),
                ),
                (
                    "clf",
                    LogisticRegression(
                        C=c_value,
                        class_weight="balanced",
                        max_iter=1000,
                        random_state=42,
                    ),
                ),
            ]
        )

    def fit(self, texts: list[str], labels: list[str]) -> "TfidfLogisticClassifier":
        cleaned = [clean_ocr_text(t) for t in texts]
        self.pipeline.fit(cleaned, labels)
        return self

    def _explain_prediction(self, cleaned_text: str, class_idx: int, top_k: int = 5) -> list[str]:
        vectorizer: TfidfVectorizer = self.pipeline.named_steps["tfidf"]
        clf: LogisticRegression = self.pipeline.named_steps["clf"]
        vec = vectorizer.transform([cleaned_text])
        if vec.nnz == 0:
            return []

        coefs = clf.coef_[class_idx] if clf.coef_.shape[0] > 1 else clf.coef_[0]
        feature_names = vectorizer.get_feature_names_out()
        indices = vec.nonzero()[1]
        contributions = [(feature_names[idx], float(vec[0, idx] * coefs[idx])) for idx in indices]
        contributions.sort(key=lambda item: item[1], reverse=True)
        return [term for term, score in contributions[:top_k] if score > 0]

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

        top_terms = self._explain_prediction(cleaned, best_idx)
        duration_ms = int(round((time.perf_counter() - start) * 1000))

        return ClassificationOutput(
            predicted_class=best_class,
            confidence=best_conf,
            class_probabilities=prob_map,
            model_name=self.model_name,
            model_version=self.model_version,
            explanation={
                "top_contributing_terms": top_terms,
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
    def load(cls, artifact_dir: str | Path) -> "TfidfLogisticClassifier":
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
