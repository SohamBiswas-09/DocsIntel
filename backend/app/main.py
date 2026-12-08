"""FastAPI application entrypoint (placeholder for Phase 1; expanded in Phase 2)."""

from fastapi import FastAPI

app = FastAPI(
    title="DocIntel API",
    version="0.1.0",
    description="Intelligent Document Classification & Information Extraction Platform",
)


@app.get("/api/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Basic liveness endpoint."""
    return {"status": "ok"}
