"""Evaluate trained document classifiers on the held-out test split and log metrics."""

from __future__ import annotations

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.classification.factory import get_classifier  # noqa: E402
from app.ml.classification.types import DOCUMENT_CLASSES  # noqa: E402


def load_test_split(path: Path) -> tuple[list[str], list[str]]:
    texts: list[str] = []
    labels: list[str] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            texts.append(row["text"])
            labels.append(row["label"])
    return texts, labels


def evaluate_model(
    model_key: str, artifact_root: Path, texts: list[str], labels: list[str]
) -> dict:
    clf = get_classifier(model_key, str(artifact_root))
    preds: list[str] = []
    latencies_ms: list[float] = []

    for text in texts:
        t0 = time.perf_counter()
        out = clf.predict(text)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        preds.append(out.predicted_class)

    acc = round(float(accuracy_score(labels, preds)), 4)
    prec, rec, macro_f1, _ = precision_recall_fscore_support(
        labels, preds, average="macro", zero_division=0
    )
    cm = confusion_matrix(labels, preds, labels=DOCUMENT_CLASSES).tolist()
    per_class = classification_report(
        labels, preds, labels=DOCUMENT_CLASSES, output_dict=True, zero_division=0
    )

    meta_file = artifact_root / model_key / "metadata.json"
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}

    return {
        "model_name": clf.model_name,
        "model_version": clf.model_version,
        "hyperparameters": meta.get("hyperparameters", {}),
        "training_time_seconds": meta.get("training_time_seconds"),
        "test_samples": len(labels),
        "accuracy": acc,
        "macro_precision": round(float(prec), 4),
        "macro_recall": round(float(rec), 4),
        "macro_f1": round(float(macro_f1), 4),
        "latency_p50_ms": round(float(np.percentile(latencies_ms, 50)), 3),
        "latency_p95_ms": round(float(np.percentile(latencies_ms, 95)), 3),
        "confusion_matrix_labels": DOCUMENT_CLASSES,
        "confusion_matrix": cm,
        "per_class_f1": {
            cls: round(float(per_class[cls]["f1-score"]), 4) for cls in DOCUMENT_CLASSES
        },
    }


def main() -> None:
    test_path = REPO_ROOT / "data" / "processed" / "test.jsonl"
    artifact_root = REPO_ROOT / "artifacts" / "classifier"
    texts, labels = load_test_split(test_path)

    models = ["tfidf_logreg", "char_word_svm"]
    experiments: list[dict] = []

    header = (
        f"{'Model':<16} {'Acc':>8} {'Prec':>8} {'Rec':>8} "
        f"{'MacroF1':>8} {'P50(ms)':>9} {'P95(ms)':>9}"
    )
    print(header)
    print("-" * len(header))

    for model_key in models:
        res = evaluate_model(model_key, artifact_root, texts, labels)
        experiments.append(res)
        print(
            f"{res['model_name']:<16} {res['accuracy']:>8.4f} {res['macro_precision']:>8.4f} "
            f"{res['macro_recall']:>8.4f} {res['macro_f1']:>8.4f} "
            f"{res['latency_p50_ms']:>9.3f} {res['latency_p95_ms']:>9.3f}"
        )

    log_payload = {
        "evaluated_at": datetime.now(UTC).isoformat(),
        "dataset_version": "synthetic_v1",
        "is_synthetic_dataset": True,
        "experiments": experiments,
    }
    out_file = REPO_ROOT / "docs" / "classification_experiment_log.json"
    out_file.write_text(json.dumps(log_payload, indent=2), encoding="utf-8")
    print(f"\nSaved experiment log to {out_file}")


if __name__ == "__main__":
    main()
