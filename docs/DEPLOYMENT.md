# DocIntel — Production Deployment Guide

DocIntel is designed to be cloud-agnostic and deployable as independent services:

```text
React SPA (Nginx) -> FastAPI Backend -> PostgreSQL 16 (Managed DB)
                                              ^
                                              |
                                     ML Worker Replica(s)
```

---

## 1. Environment Separation

`APP_ENV` controls strictness in `backend/app/config/settings.py`:

| Environment | Behavior |
|---|---|
| `development` | Relaxed local defaults, SQLite or local Postgres, hot reload. |
| `testing` | Isolated in-memory SQLite, temp storage directory, rate limiter toggleable. |
| `production` | Enforces `len(JWT_SECRET_KEY) >= 32`, rejects placeholder secrets, rejects wildcard `CORS_ORIGINS=*`, enables rate limiting. |

---

## 2. Required Production Environment Variables

Generate a cryptographically strong JWT secret:
```bash
openssl rand -hex 32
```

Set the following variables in your deployment secret manager or `.env.production`:
```env
APP_ENV=production
LOG_LEVEL=INFO
DATABASE_URL=postgresql+psycopg://<user>:<password>@<db-host>:5432/<db-name>?sslmode=require
JWT_SECRET_KEY=<64-hex-char-secret>
CORS_ORIGINS=https://your-domain.example.com
OCR_ENGINE=rapidocr
PREPROCESSING_STRATEGY=raw
CLASSIFIER_BACKEND=tfidf
WORKER_POLL_INTERVAL_SECONDS=1.5
WORKER_MAX_ATTEMPTS=3
```

---

## 3. One-Click Deployment on Render (Free Tier Blueprint)

This repository includes [render.yaml](../render.yaml) and [Dockerfile.render](../Dockerfile.render) configured for Render's free tier:
- **`docintel-db`**: Managed PostgreSQL database (`free` plan).
- **`docintel-api`**: Docker Web Service running FastAPI + an embedded background ML worker (`ENABLE_EMBEDDED_WORKER=true`) with the baseline `tfidf_logreg` model pre-baked into the image for fast cold starts and `MAX_PDF_PAGES=5` for 512 MB RAM safety.
- **`docintel-web`**: Static Site serving the Vite + React bundle with SPA `/* -> /index.html` rewrite.

### Steps
1. Sign in to [Render](https://dashboard.render.com/) and click **New + → Blueprint**.
2. Connect your GitHub repository `SohamBiswas-09/DocsHunt` (branch `main`).
3. Render reads `render.yaml` and provisions `docintel-db`, `docintel-api`, and `docintel-web` automatically.
4. Once both web services finish building, check their assigned URLs:
   - If Render appended a random suffix (e.g. `https://docintel-web-xxxx.onrender.com` or `https://docintel-api-xxxx.onrender.com`), update:
     - `CORS_ORIGINS` on `docintel-api` to your exact `docintel-web` URL.
     - `VITE_API_BASE_URL` on `docintel-web` to `https://<your-api-host>/api`, then trigger a manual redeploy of `docintel-web`.
5. Note: Free Render services sleep after 15 minutes of inactivity; the first request after sleep takes ~30–60s to wake up.

---

## 4. Deploying with Production Docker Compose

```bash
# Start API, 2 ML worker replicas, and Nginx frontend against managed PostgreSQL
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

- `backend/docker-entrypoint.sh` automatically runs `alembic upgrade head` before launching Uvicorn.
- `worker` uses PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED`, allowing safe horizontal scaling:
  ```bash
  docker compose -f docker-compose.prod.yml up -d --scale worker=4
  ```
- Place a TLS-terminating reverse proxy (Caddy, Traefik, Nginx, or Cloud Load Balancer) in front of the `frontend` service for HTTPS.

---

## 4. Independent Service Deployment (Railway / Render / Fly.io / AWS ECS)

Because the repository separates Dockerfiles (`frontend/Dockerfile`, `backend/Dockerfile`, `backend/Dockerfile.worker`), each service can be deployed independently:
1. **Database:** Provision managed PostgreSQL 16 (Neon, Supabase, RDS, or Render Postgres).
2. **Backend API:** Deploy `backend/Dockerfile` with `DATABASE_URL`, `JWT_SECRET_KEY`, `CORS_ORIGINS`, and shared storage volume (or swap `StorageBackend` to S3/R2 for multi-host deployments).
3. **ML Worker:** Deploy `backend/Dockerfile.worker` with the same `DATABASE_URL` and shared storage.
4. **Frontend:** Deploy `frontend/Dockerfile` (or static Vite build on Cloudflare Pages / Vercel) with `VITE_API_BASE_URL=https://api.your-domain.example.com/api`.

---

## 5. Post-Deployment Verification Checklist

1. `GET /api/health` → `200 {"status": "ok", "environment": "production", ...}`
2. `GET /api/health/ready` → `200 {"status": "ready", "database": "ok"}`
3. Register an account via `POST /api/auth/register` and verify `GET /api/auth/me`.
4. Upload `data/samples/sample_invoice.pdf` via the UI or `POST /api/documents/upload`.
5. Confirm `GET /api/jobs/{job_id}` transitions `queued → running (ocr → classification → extraction) → completed`.
6. Inspect extracted fields, confidence badges, validation status, and download both JSON and CSV exports.
