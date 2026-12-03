"""Health endpoints for Kubernetes probes (R11)."""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health/live", summary="Liveness probe")
def health_live() -> dict[str, str]:
    """Returns 200 while the process is running."""
    return {"status": "ok"}
