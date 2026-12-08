"""Abstract BaseClassifier contract for interchangeable ML document classifiers."""

from abc import ABC, abstractmethod
from pathlib import Path

from app.ml.classification.types import ClassificationOutput


class BaseClassifier(ABC):
    """Contract for trainable, serializable, and servable document classifiers."""

    model_name: str
    model_version: str

    @abstractmethod
    def predict(
        self,
        text: str,
        *,
        confidence_threshold: float = 0.0,
    ) -> ClassificationOutput:
        """Classify raw OCR text and return predicted class + full probability map."""

    @abstractmethod
    def save(self, artifact_dir: str | Path) -> Path:
        """Persist trained model weights and metadata manifest to disk."""

    @classmethod
    @abstractmethod
    def load(cls, artifact_dir: str | Path) -> "BaseClassifier":
        """Load a previously saved classifier artifact from disk."""
