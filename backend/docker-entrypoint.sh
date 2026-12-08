#!/usr/bin/env sh
set -eu

echo "Running Alembic database migrations..."
alembic upgrade head

PORT_TO_BIND="${PORT:-8000}"
echo "Starting DocIntel FastAPI server on port ${PORT_TO_BIND}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT_TO_BIND}"
