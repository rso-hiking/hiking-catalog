"""Catalog service entry point: the composition root.

The only place that knows which concrete adapters are used. It builds them,
injects them into the use cases and creates the FastAPI app.
"""

import logging

from fastapi import FastAPI

from app.adapters.db.repository import PostgresTrailRepository
from app.adapters.db.session import create_db_engine, create_session_factory
from app.adapters.memory import SAMPLE_TRAILS, InMemoryTrailRepository
from app.config import Settings
from app.domain.ports import TrailRepository
from app.usecases.get_trail import GetTrail
from app.usecases.import_trails import ImportTrails
from app.usecases.search_trails import SearchTrails
from app.web import features, health, routes
from app.web.errors import register_error_handlers

logger = logging.getLogger(__name__)

# Shown at the top of /docs (Markdown).
DESCRIPTION = """
Hiking trails in Slovenia: search them, show one with its route, import new ones.

- JSON field names are **camelCase**; coordinates are WGS 84 degrees.
- In our JSON a point is `{"lat": .., "lon": ..}`; only the GeoJSON endpoint uses the GeoJSON
  order `[longitude, latitude]`.
- Every error has the same shape, `{"code": "...", "message": "..."}`. Codes:
  `VALIDATION_ERROR` (422), `TRAIL_NOT_FOUND` (404), `INVALID_TRAIL` (422),
  `FEATURE_DISABLED` (403).
"""

# Descriptions of the groups ("tags") the endpoints are listed under in /docs.
TAGS = [
    {"name": "trails", "description": "Search, show and import trails."},
    {"name": "config", "description": "Which optional features are switched on."},
    {"name": "health", "description": "Probes for Kubernetes (liveness, readiness)."},
]


def configure_logging(level: str) -> None:
    """Plain text logs to stdout (structured JSON logs come in Phase 5).

    All our loggers are named app.<module> (logging.getLogger(__name__)), so one level on the
    "app" logger controls all of them. uvicorn's own logs are not affected.
    """
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("app").setLevel(level)


def build_repository(settings: Settings) -> TrailRepository:
    """PostgreSQL when DATABASE_URL is set, otherwise in-memory sample trails (no DB needed)."""
    if settings.database_url:
        # Never log the URL itself: it contains the database password.
        logger.info("Storage: PostgreSQL")
        engine = create_db_engine(settings.database_url)
        return PostgresTrailRepository(create_session_factory(engine))
    logger.info("Storage: in-memory sample trails (DATABASE_URL is not set)")
    return InMemoryTrailRepository(SAMPLE_TRAILS)


def create_app(
    repository: TrailRepository | None = None, settings: Settings | None = None
) -> FastAPI:
    """Build the app. Tests can pass their own repository and settings."""
    if settings is None:
        settings = Settings()
    configure_logging(settings.log_level)
    logger.info(
        "Config: log level %s, feature trail_import=%s",
        settings.log_level,
        settings.feature_trail_import,
    )
    if repository is None:
        repository = build_repository(settings)

    app = FastAPI(
        title="Catalog service",
        description=DESCRIPTION,
        version="0.1.0",
        openapi_tags=TAGS,
    )
    app.state.settings = settings
    app.state.repository = repository  # for the readiness probe (web/health.py)
    app.state.search_trails = SearchTrails(repository)
    app.state.get_trail = GetTrail(repository)
    app.state.import_trails = ImportTrails(repository)

    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(routes.router)
    app.include_router(features.router)
    return app


app = create_app()
