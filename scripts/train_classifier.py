"""Train document classification models and persist versioned artifacts."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from sklearn.metrics import accuracy_score, f1_score

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.classification.char_svm_classifier import CharWordSVMClassifier  # noqa: E402
from app.ml.classification.tfidf_classifier import TfidfLogisticClassifier  # noqa: E402


def load_jsonl(path: Path) -> tuple[list[str], list[str]]:
    texts: list[str] = []
    labels: list[str] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            texts.append(row["text"])
            labels.append(row["label"])
    return texts, labels


def train_and_save(model_key: str, data_dir: Path, artifact_root: Path, version: str) -> None:
    train_texts, train_labels = load_jsonl(data_dir / "train.jsonl")
    val_texts, val_labels = load_jsonl(data_dir / "val.jsonl")

    t0 = time.perf_counter()
    if model_key == "tfidf_logreg":
        model = TfidfLogisticClassifier(model_version=version)
        model.fit(train_texts, train_labels)
    elif model_key == "char_word_svm":
        model = CharWordSVMClassifier(model_version=version)
        model.fit(train_texts, train_labels)
    else:
        raise ValueError(f"Unsupported training model '{model_key}'")
    train_seconds = round(time.perf_counter() - t0, 3)

    val_preds = [model.predict(t).predicted_class for t in val_texts]
    val_acc = round(float(accuracy_score(val_labels, val_preds)), 4)
    val_macro_f1 = round(float(f1_score(val_labels, val_preds, average="macro")), 4)

    out_dir = model.save(artifact_root / model_key)
    meta_path = out_dir / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["training_time_seconds"] = train_seconds
    meta["train_samples"] = len(train_texts)
    meta["val_samples"] = len(val_texts)
    meta["val_accuracy"] = val_acc
    meta["val_macro_f1"] = val_macro_f1
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(
        f"Trained {model_key:<15} | time={train_seconds:.3f}s | "
        f"val_acc={val_acc:.4f} | val_macro_f1={val_macro_f1:.4f} | saved={out_dir}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Train DocIntel document classifiers.")
    parser.add_argument(
        "--model",
        choices=["tfidf_logreg", "char_word_svm", "all"],
        default="all",
    )
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data" / "processed")
    parser.add_argument("--artifact-dir", type=Path, default=REPO_ROOT / "artifacts" / "classifier")
    parser.add_argument("--version", default="v1.0")
    args = parser.parse_args()

    models = ["tfidf_logreg", "char_word_svm"] if args.model == "all" else [args.model]
    for model_key in models:
        train_and_save(model_key, args.data_dir, args.artifact_dir, args.version)


if __name__ == "__main__":
    main()
