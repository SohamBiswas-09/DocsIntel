#!/usr/bin/env sh
set -eu

echo "Running Alembic database migrations..."
alembic upgrade head

echo "Starting DocIntel FastAPI server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
