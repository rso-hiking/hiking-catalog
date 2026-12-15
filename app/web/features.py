"""GET /config/features: which optional features are switched on (R14 feature flags).

The UI reads it to show or hide things, e.g. an "Import" button only when trailImport is on.
"""

from fastapi import APIRouter, Request

from app.web.schemas import FeaturesOut

router = APIRouter(tags=["config"])


@router.get("/config/features", summary="Feature flags")
def get_features(request: Request) -> FeaturesOut:
    """The feature flags of this deployment (set in the chart's ConfigMap or by env vars)."""
    settings = request.app.state.settings
    return FeaturesOut(trail_import=settings.feature_trail_import)
