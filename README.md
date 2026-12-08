# DocIntel — Intelligent Document Classification & Information Extraction Platform

Production-oriented Document AI platform combining Computer Vision preprocessing, OCR, Machine Learning document classification, document-specific hybrid information extraction, confidence scoring, validation, REST APIs, and a React dashboard.

> **Status:** Phase 1 — Repository & Environment Setup complete. Core backend, OCR, ML, extraction, worker, and dashboard modules are being built incrementally.

## Project Structure

```text
DocsHunt/
├── backend/          # FastAPI API, SQLAlchemy models, ML/OCR services, background worker, tests
├── frontend/         # React (Vite) + React Router + Tailwind CSS + Axios dashboard
├── scripts/          # Offline dataset generation, model training, evaluation, and benchmarks
├── data/samples/     # Sample synthetic documents for demos and tests
├── artifacts/        # Trained model artifacts (gitignored)
├── docs/             # Architecture notes, experiment logs, and evaluation reports
├── docker-compose.yml
└── .env.example
```

## Quick Start (Local Development)

### 1. Environment Configuration
```bash
cp .env.example .env
```

### 2. Start PostgreSQL (Optional via Docker)
```bash
docker compose up -d postgres
```

### 3. Backend Setup
```bash
cd backend
uv venv --python 3.11
.venv\Scripts\activate
uv pip install -r requirements.txt
ruff check .
pytest
```

### 4. Frontend Setup
```bash
cd frontend
npm install
npm run lint
npm run build
npm run dev
```
