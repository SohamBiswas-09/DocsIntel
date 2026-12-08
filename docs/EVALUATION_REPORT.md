# DocIntel — Reproducible Evaluation & Benchmark Report

All metrics in this report were measured directly by executing the scripts in `scripts/`. No metrics are estimated or fabricated.

---

## 1. OCR Preprocessing Ablation Study

**Script:** `scripts/evaluate_ocr.py`  
**Artifact:** `docs/ocr_evaluation_results.json`  
**Engine:** `rapidocr_ppocrv4 v1.4.4` (PaddleOCR PP-OCRv4 ONNX on CPU)  
**Dataset:** Controlled synthetic invoice images — clean vs. degraded (+4.5° rotation, low contrast, Gaussian noise, blur).

| Dataset | Strategy | CER | WER | Avg Conf | Preprocess (ms) | OCR (ms) |
|---|---|---:|---:|---:|---:|---:|
| `synthetic_clean` | `raw` | 0.0000 | 0.0000 | 0.9879 | 0 | 1556 |
| `synthetic_clean` | `light` | 0.0000 | 0.0000 | 0.9902 | 59 | 1351 |
| `synthetic_clean` | `deskew_denoise` | 0.0000 | 0.0000 | 0.9879 | 14 | 1680 |
| `synthetic_clean` | `binarized` | 0.0000 | 0.0000 | 0.9938 | 16 | 1612 |
| `synthetic_degraded` | `raw` | 0.0000 | 0.0000 | 0.9898 | 1 | 1985 |
| `synthetic_degraded` | `light` | 0.0000 | 0.0000 | 0.9850 | 6 | 2143 |
| `synthetic_degraded` | `deskew_denoise` | 0.0546 | 0.6667 | 0.9764 | 21 | 2172 |
| `synthetic_degraded` | `binarized` | 0.0000 | 0.0000 | 0.9899 | 20 | 2229 |

**Finding:** PP-OCRv4 natively handles mild skew (`raw` achieved `0.0000` CER/WER on `synthetic_degraded`), whereas blind `deskew_denoise` degraded WER to `0.6667` due to bilateral smoothing + interpolation blur. Keeping `raw` as the default strategy is empirically justified.

---

## 2. Document Classification Experiments

**Scripts:** `scripts/generate_dataset.py`, `scripts/train_classifier.py --model all`, `scripts/evaluate_classifier.py`  
**Artifacts:** `docs/dataset_metadata.json`, `docs/classification_experiment_log.json`  
**Dataset (`synthetic_v1`, synthetic):** 1,000 imbalanced 5-class documents (`600 train / 200 val / 200 test`) with disjoint entity vocabularies across splits and 2%–14% simulated OCR character noise.

| Model | Train Time (s) | Accuracy | Macro Precision | Macro Recall | Macro F1 | P50 Latency (ms) | P95 Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `tfidf_logreg` (baseline) | 0.280 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 6.715 | 8.415 |
| `char_word_svm` (word+char n-grams + calibrated LinearSVC) | 0.977 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 8.187 | 10.681 |

**Limitations:** `1.0000` Macro F1 on `synthetic_v1` reflects clean domain separability of synthetic templates and must **not** be extrapolated to real-world multi-layout scanned corpora (e.g., RVL-CDIP / SROIE). `TransformerClassifier` (Hugging Face + PyTorch) is implemented behind `BaseClassifier` for GPU/extended training runs.

---

## 3. Field-Level Information Extraction Evaluation

**Script:** `scripts/evaluate_extraction.py`  
**Artifact:** `docs/extraction_evaluation_results.json`  
**Dataset:** 5 labeled synthetic documents (39 expected fields across all 4 v1 classes).

| Document Type | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| `certificate` | 7 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| `invoice` | 19 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| `receipt` | 8 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| `resume` | 5 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 |
| **Micro Overall** | **39** | **0** | **0** | **1.0000** | **1.0000** | **1.0000** |

*Note: The initial evaluation run surfaced 3 real regex/parser bugs (`Micro F1 = 0.8312`) that were diagnosed and resolved before achieving `1.0000` on the synthetic suite.*

---

## 4. End-to-End Performance & Memory Benchmark (CPU)

**Script:** `scripts/benchmark_pipeline.py`  
**Artifact:** `docs/performance_benchmark_results.json`  
**Pipeline:** `PyMuPDF (180 DPI)` → `raw` → `rapidocr_ppocrv4 v1.4.4` → `tfidf_logreg v1.0` → `InvoiceExtractor` + `validation_service`.

| Pages | PDF Render (ms) | Preprocess (ms) | OCR (ms) | Classification (ms) | Extraction + Validation (ms) | Total (ms) | Throughput (pages/s) | Process RSS (MB) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 18.5 | 2.6 | 2434.0 | 9.44 | 0.72 | 2465.3 | 0.406 | 296.1 |
| 5 | 49.6 | 19.2 | 13099.9 | 9.53 | 0.84 | 13179.2 | 0.379 | 332.9 |
| 10 | 102.0 | 32.3 | 22959.1 | 10.03 | 0.85 | 23104.6 | 0.433 | 377.8 |

**Key Bottleneck Analysis:**
- **OCR accounts for >98.5% of total CPU latency** (~2.3–2.6 s/page), whereas PDF rendering (<0.5%), classification (~9–10 ms), and extraction + validation (<1 ms) are negligible.
- Peak RSS memory grows modestly from `296.1 MB` (1 page) to `377.8 MB` (10 pages).
- This empirically justifies the asynchronous background worker architecture (`Phase 7`) and identifies horizontal worker scaling or GPU ONNX acceleration as the primary throughput lever.

---

## 5. Reproduction Commands

```powershell
backend\.venv\Scripts\python.exe scripts\generate_samples.py
backend\.venv\Scripts\python.exe scripts\evaluate_ocr.py
backend\.venv\Scripts\python.exe scripts\generate_dataset.py
backend\.venv\Scripts\python.exe scripts\train_classifier.py --model all
backend\.venv\Scripts\python.exe scripts\evaluate_classifier.py
backend\.venv\Scripts\python.exe scripts\evaluate_extraction.py
backend\.venv\Scripts\python.exe scripts\benchmark_pipeline.py
```
