"""Transformer-based document classifier (Hugging Face Transformers + PyTorch)."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.exceptions import ServiceUnavailableError
from app.ml.classification.base import BaseClassifier
from app.ml.classification.preprocessing import clean_ocr_text
from app.ml.classification.types import ClassificationOutput, DocumentClass


class TransformerClassifier(BaseClassifier):
    """Fine-tuned Hugging Face sequence classifier (e.g., distilbert-base-uncased)."""

    model_name = "transformer"

    def __init__(
        self,
        *,
        model_version: str = "v1.0",
        base_model: str = "distilbert-base-uncased",
        max_length: int = 384,
    ) -> None:
        self.model_version = model_version
        self.base_model = base_model
        self.max_length = max_length
        self._tokenizer: Any = None
        self._model: Any = None
        self._id2label: dict[int, str] = {}

    def _require_torch_transformers(self) -> tuple[Any, Any, Any]:
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as exc:
            raise ServiceUnavailableError(
                "PyTorch and transformers are required for TransformerClassifier. "
                "Install requirements-ml.txt or use CLASSIFIER_BACKEND=tfidf|char_word_svm."
            ) from exc
        return torch, AutoTokenizer, AutoModelForSequenceClassification

    def predict(
        self,
        text: str,
        *,
        confidence_threshold: float = 0.0,
    ) -> ClassificationOutput:
        if self._model is None or self._tokenizer is None:
            raise ServiceUnavailableError("TransformerClassifier model is not loaded")

        torch, _, _ = self._require_torch_transformers()
        start = time.perf_counter()
        cleaned = clean_ocr_text(text)

        inputs = self._tokenizer(
            cleaned,
            truncation=True,
            max_length=self.max_length,
            padding=True,
            return_tensors="pt",
        )
        with torch.no_grad():
            logits = self._model(**inputs).logits
            probs = torch.softmax(logits, dim=-1).squeeze(0).cpu().tolist()

        prob_map = {
            self._id2label[idx]: round(float(prob), 4)
            for idx, prob in sorted(enumerate(probs), key=lambda x: x[1], reverse=True)
        }
        best_idx = max(range(len(probs)), key=lambda i: probs[i])
        best_class = self._id2label[best_idx]
        best_conf = round(float(probs[best_idx]), 4)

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
            explanation={"base_model": self.base_model, "fallback_to_other": fallback_applied},
            processing_time_ms=duration_ms,
        )

    def save(self, artifact_dir: str | Path) -> Path:
        if self._model is None or self._tokenizer is None:
            raise ServiceUnavailableError("Cannot save uninitialized TransformerClassifier")
        target = Path(artifact_dir)
        target.mkdir(parents=True, exist_ok=True)
        self._model.save_pretrained(target)
        self._tokenizer.save_pretrained(target)
        manifest = {
            "model_name": self.model_name,
            "model_version": self.model_version,
            "base_model": self.base_model,
            "max_length": self.max_length,
            "classes": [self._id2label[i] for i in sorted(self._id2label)],
            "saved_at": datetime.now(UTC).isoformat(),
        }
        (target / "metadata.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return target

    @classmethod
    def load(cls, artifact_dir: str | Path) -> "TransformerClassifier":
        target = Path(artifact_dir)
        if not target.is_dir():
            raise ServiceUnavailableError(f"Transformer artifact directory not found: '{target}'")

        _, auto_tokenizer, auto_model = cls()._require_torch_transformers()
        meta_file = target / "metadata.json"
        metadata: dict[str, Any] = (
            json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}
        )

        instance = cls(
            model_version=metadata.get("model_version", "v1.0"),
            base_model=metadata.get("base_model", "distilbert-base-uncased"),
            max_length=metadata.get("max_length", 384),
        )
        instance._tokenizer = auto_tokenizer.from_pretrained(target)
        instance._model = auto_model.from_pretrained(target)
        instance._model.eval()
        instance._id2label = {int(k): str(v) for k, v in instance._model.config.id2label.items()}
        return instance
