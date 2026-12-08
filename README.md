# DocIntel — Intelligent Document Classification & Information Extraction Platform

Production-oriented **Document AI platform** combining Computer Vision preprocessing, OCR, Machine Learning document classification, document-specific hybrid information extraction, heuristic confidence scoring, deterministic data validation, asynchronous job processing, JWT security, and a React dashboard.

---

## Features

- **Secure Document Ingestion:** Drag-and-drop PDF/image uploads (`PDF`, `PNG`, `JPEG`, `TIFF`) with server-side magic-byte MIME verification, extension cross-checking, `Pillow`/`PyMuPDF` structural integrity & page-limit checks, and UUID-only disk storage.
- **Pluggable CV & OCR Pipeline:** `PyMuPDF` PDF rendering, configurable OpenCV preprocessing strategies (`raw`, `light`, `deskew_denoise`, `binarized`), and an interchangeable `OCREngine` interface (`RapidOCREngine` running PaddleOCR PP-OCRv4 ONNX on CPU, plus swappable `PaddleOCREngine`) preserving per-token bounding boxes and confidences.
- **Genuine ML Document Classification:** Trainable, versioned 5-class (`invoice`, `receipt`, `resume`, `certificate`, `other`) classifiers behind `BaseClassifier` — baseline `TF-IDF + Logistic Regression` (with top-term explainability), OCR-noise-resilient `Char+Word TF-IDF + Calibrated LinearSVC`, and lazy-loaded Hugging Face `TransformerClassifier`.
- **Document-Specific Hybrid Extraction:** Open/closed `ExtractorRegistry` routing to `InvoiceExtractor`, `ReceiptExtractor` (with multi-line `items[]`), `ResumeExtractor` (with nested `education[]`, `skills[]`, `experience[]`, `projects[]`, `certifications[]`), and `CertificateExtractor`.
- **Confidence vs. Validation Separation:** Transparent heuristic confidence scoring (`high > 0.90`, `review 0.70–0.90`, `manual < 0.70`) kept strictly separate from deterministic validation (`subtotal + tax ≈ total_amount`, `due_date >= invoice_date`, email/ISO-date/numeric format checks, required fields).
- **Asynchronous Background Worker:** PostgreSQL `FOR UPDATE SKIP LOCKED` job queue with stage tracking (`ocr → classification → extraction → completed`), automatic retry up to `max_attempts`, and failure recovery.
- **Full-Stack React Dashboard:** JWT Login/Register, KPI overview, live job polling, paginated filterable history, side-by-side original document viewer + classification probability bars + extracted fields table + OCR raw text/token viewer, and authenticated JSON/CSV export.

---

## System Architecture

```mermaid
flowchart LR
    User["User Browser"] --> FE["React + Tailwind Dashboard (Nginx)"]
    FE -- "REST API (Bearer JWT)" --> API["FastAPI Backend"]
    API --> Storage["StorageBackend (Local UUID / S3 Interface)"]
    API --> DB[("PostgreSQL 16 (Relational + JSONB + Job Queue)")]
    Worker["ML Background Worker"] -- "FOR UPDATE SKIP LOCKED" --> DB
    Worker -- "Read Uploaded Files" --> Storage
    subgraph Pipeline["Modular Document AI Pipeline"]
        P1["PDF Renderer (PyMuPDF)"] --> P2["CV Preprocessor (OpenCV)"]
        P2 --> P3["OCR Engine (PP-OCRv4 ONNX / PaddleOCR)"]
        P3 --> P4["ML Classifier (TF-IDF / Char-Word SVM / Transformer)"]
        P4 --> P5["Extractor Router (Invoice / Receipt / Resume / Certificate)"]
        P5 --> P6["Heuristic Confidence + Deterministic Validation"]
    end
    Worker --> Pipeline
```

---

## Database Schema

```mermaid
erDiagram
    users ||--o{ documents : owns
    documents ||--o{ document_pages : has
    documents ||--o{ ocr_results : produces
    document_pages ||--o| ocr_results : yields
    documents ||--o{ classification_results : classified_by
    documents ||--o{ extracted_fields : contains
    documents ||--o{ processing_jobs : tracked_by
```

All 7 tables (`users`, `documents`, `document_pages`, `ocr_results`, `classification_results`, `extracted_fields`, `processing_jobs`) are managed via SQLAlchemy 2.0 and Alembic migrations ([0001_initial_schema.py](backend/alembic/versions/0001_initial_schema.py)), using native PostgreSQL `JSONB` and `UUID` types with SQLite compatibility for isolated tests.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, Vite 6, React Router 7, Tailwind CSS 4, Axios, Lucide React |
| **Backend API** | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Uvicorn |
| **Security** | PyJWT (HS256), bcrypt password hashing, per-IP sliding-window rate limiting |
| **CV & OCR** | PyMuPDF, OpenCV (`opencv-python-headless`), Pillow, RapidOCR (PP-OCRv4 ONNX), PaddleOCR adapter |
| **ML & NLP** | scikit-learn, joblib, NumPy, Pandas, python-dateutil, PyTorch + Hugging Face Transformers (optional `requirements-ml.txt`) |
| **Database & Infra** | PostgreSQL 16, Docker, Docker Compose, Nginx, GitHub Actions CI |

---

## Project Structure

```text
DocsHunt/
├── backend/
│   ├── alembic/                    # Alembic environment & schema migrations
│   ├── app/
│   │   ├── api/routes/             # health, auth, documents, jobs, stats
│   │   ├── api/dependencies/       # JWT auth & DB session dependencies
│   │   ├── config/                 # Environment-aware Pydantic Settings
│   │   ├── core/                   # security, rate_limit, logging, exceptions
│   │   ├── db/                     # SQLAlchemy 2.0 base & session factories
│   │   ├── models/                 # 7 ORM models
│   │   ├── schemas/                # Pydantic request/response DTOs
│   │   ├── services/               # auth, document, file_validation, storage, ocr, classification, extraction, validation, export, job
│   │   ├── ml/
│   │   │   ├── preprocessing/      # PyMuPDF renderer & OpenCV strategies
│   │   │   ├── ocr/                # OCREngine interface, RapidOCR, PaddleOCR
│   │   │   ├── classification/     # BaseClassifier, TF-IDF+LR, Char-Word SVM, Transformer
│   │   │   └── extraction/         # BaseExtractor, 4 extractors, parsers, layout utils, registry
│   │   └── worker/                 # Async pipeline orchestrator & polling runner
│   ├── tests/                      # 57 unit, API, and integration tests
│   ├── Dockerfile                  # Backend API container
│   └── Dockerfile.worker           # Standalone ML worker container
├── frontend/                       # React + Tailwind dashboard + Nginx Dockerfile
├── scripts/                        # Dataset generation, training, OCR/ML/extraction eval, benchmarking
├── data/samples/                   # 4 synthetic sample PDFs (invoice, receipt, resume, certificate)
├── docs/                           # Evaluation report, experiment JSON logs, deployment guide
├── .github/workflows/ci.yml        # Automated lint, Postgres migrations, tests, frontend & Docker builds
├── docker-compose.yml              # Full 4-service local stack
└── docker-compose.prod.yml         # Production stack configuration
```

---

## REST API Overview

All protected routes require `Authorization: Bearer <token>` and enforce strict per-user ownership on the backend.

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health`, `/api/health/ready` | Liveness and DB readiness probes |
| `POST` | `/api/auth/register`, `/api/auth/login` | Register / authenticate and issue JWT |
| `GET` | `/api/auth/me` | Current authenticated user profile |
| `POST` | `/api/documents/upload` | Validate, store, and enqueue document (`202 Accepted` + `job_id`) |
| `GET` | `/api/documents` | Paginated, filterable (`?status=&doc_type=`) document list |
| `GET` / `DELETE` | `/api/documents/{id}` | Retrieve metadata or cascade-delete document + files |
| `GET` | `/api/documents/{id}/file` | Stream original uploaded document binary |
| `POST` / `GET` | `/api/documents/{id}/ocr` | Run or retrieve structured OCR text, bounding boxes, confidences |
| `POST` / `GET` | `/api/documents/{id}/classification` | Run or retrieve ML classification probabilities & explanation |
| `POST` / `GET` | `/api/documents/{id}/extraction` | Run or retrieve extracted fields, confidence tiers, validation status |
| `GET` | `/api/documents/{id}/export/json` | Download structured JSON export |
| `GET` | `/api/documents/{id}/export/csv` | Download flattened CSV export |
| `POST` / `GET` | `/api/documents/{id}/reprocess`, `/jobs` | Re-enqueue processing or view document job history |
| `GET` | `/api/jobs/{job_id}` | Poll job status, current stage, attempts, and errors |
| `GET` | `/api/stats/summary` | Dashboard KPI summary and document-type counts |

---

## Running Locally

### Option A — Docker Compose (Recommended)
```bash
cp .env.example .env
docker compose up --build
```
Open `http://localhost:5173`. Nginx serves the React dashboard and proxies `/api/*` to FastAPI.

### Option B — Local Python + Node Development
```powershell
# 1. Configure environment
cp .env.example .env

# 2. Backend setup & model training
cd backend
uv venv --python 3.11
.\.venv\Scripts\activate
uv pip install -r requirements.txt
alembic upgrade head
cd ..
backend\.venv\Scripts\python.exe scripts\generate_dataset.py
backend\.venv\Scripts\python.exe scripts\train_classifier.py --model all

# 3. Start Backend API (Terminal 1)
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload

# 4. Start Background ML Worker (Terminal 2)
cd backend
.\.venv\Scripts\python.exe -m app.worker.runner

# 5. Start Frontend Dashboard (Terminal 3)
cd frontend
npm install
npm run dev
```

---

## Running Tests & Quality Checks

```powershell
# Backend lint, format check, and full 57-test suite (unit + API + migrations + real-ML E2E)
cd backend
.\.venv\Scripts\ruff.exe check . ..\scripts
.\.venv\Scripts\ruff.exe format --check . ..\scripts
.\.venv\Scripts\pytest.exe -v

# Frontend lint and production build
cd frontend
npm run lint
npm run build
```

---

## Measured Evaluation & Performance Results

All numbers below were measured directly by running the scripts in `scripts/`. Full methodology, ablation tables, and limitations are documented in [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md).

- **OCR Preprocessing Ablation (`scripts/evaluate_ocr.py`, `rapidocr_ppocrv4 v1.4.4`, synthetic clean & degraded images):** `raw` achieved `0.0000` CER/WER on both clean (`1556 ms`) and degraded (`1985 ms`, +4.5° skew + noise + blur) images; blind `deskew_denoise` degraded WER to `0.6667`, empirically justifying `raw` as default.
- **ML Classification (`scripts/evaluate_classifier.py`, `synthetic_v1`, 1,000 imbalanced 5-class docs, 2%–14% OCR noise):**
  - `tfidf_logreg`: `0.280s` train, `1.0000` Macro F1 on synthetic test split, `6.715 ms` P50 / `8.415 ms` P95 latency.
  - `char_word_svm`: `0.977s` train, `1.0000` Macro F1 on synthetic test split, `8.187 ms` P50 / `10.681 ms` P95 latency.
- **Information Extraction (`scripts/evaluate_extraction.py`, 5 labeled synthetic documents, 39 fields):** `1.0000` Micro F1 across `invoice`, `receipt`, `resume`, and `certificate` after fixing 3 regex/amount-parsing edge cases caught during initial evaluation (`0.8312 → 1.0000`).
- **End-to-End CPU Benchmark (`scripts/benchmark_pipeline.py`):**
  - **1-page PDF:** `2465.3 ms` total (`2434.0 ms` OCR, `9.44 ms` classification, `0.72 ms` extraction+validation), `0.406 pages/s`, `296.1 MB` RSS.
  - **5-page PDF:** `13179.2 ms` total, `0.379 pages/s`, `332.9 MB` RSS.
  - **10-page PDF:** `23104.6 ms` total, `0.433 pages/s`, `377.8 MB` RSS.

---

## Demo Workflow

1. Open `http://localhost:5173` and register an account on `/register`.
2. Navigate to **Upload** and drag-and-drop any file from `data/samples/` (`sample_invoice.pdf`, `sample_receipt.pdf`, `sample_resume.pdf`, `sample_certificate.pdf`).
3. Watch the live job status card transition from `queued → ocr → classification → extraction → completed`.
4. Click **View Document** to inspect the original PDF, predicted class probabilities, extracted fields with confidence tiers and deterministic validation badges, raw OCR text/bounding boxes, and export to JSON or CSV.

---

## Security & Deployment

- Untrusted upload defense: magic-byte MIME sniffing, extension cross-check, structural integrity parsing (`Pillow`/`PyMuPDF`), page/size caps, UUID-only storage paths.
- Auth & isolation: `bcrypt` password hashing, HS256 JWT tokens, per-IP sliding-window rate limiting, and strict backend `user_id` ownership filtering across all document, job, export, and stats queries.
- Production deployment instructions: see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docker-compose.prod.yml](docker-compose.prod.yml).

---

## Limitations & Future Work

- **Synthetic Evaluation Datasets:** Current ML/OCR/extraction benchmarks use controlled synthetic fixtures; real-world multi-layout scanned datasets (e.g., RVL-CDIP, SROIE, FUNSD) are required before claiming production accuracy SLAs.
- **CPU OCR Bottleneck:** OCR represents >98.5% of total CPU latency (~2.3–2.6 s/page); enabling GPU ONNX execution or scaling worker replicas horizontally is the primary lever for higher throughput.
- **Future Extensions:** Fine-tuning `TransformerClassifier` on real public corpora, layout-aware vs. OCR-only extraction ablation, interactive canvas bounding-box overlays, S3/MinIO storage adapter, and human-in-the-loop field correction.
