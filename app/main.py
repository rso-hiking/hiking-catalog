"""Catalog service entry point: the composition root.

The only place that knows which concrete adapters are used. It builds them,
injects them into the use cases and creates the FastAPI app.
"""

from fastapi import FastAPI

from app.adapters.db.repository import PostgresTrailRepository
from app.adapters.db.session import create_db_engine, create_session_factory
from app.adapters.memory import SAMPLE_TRAILS, InMemoryTrailRepository
from app.config import Settings
from app.domain.ports import TrailRepository
from app.usecases.get_trail import GetTrail
from app.usecases.import_trails import ImportTrails
from app.usecases.search_trails import SearchTrails
from app.web import health, routes
from app.web.errors import register_error_handlers


def build_repository(settings: Settings) -> TrailRepository:
    """PostgreSQL when DATABASE_URL is set, otherwise in-memory sample trails (no DB needed)."""
    if settings.database_url:
        engine = create_db_engine(settings.database_url)
        return PostgresTrailRepository(create_session_factory(engine))
    return InMemoryTrailRepository(SAMPLE_TRAILS)


def create_app(repository: TrailRepository | None = None) -> FastAPI:
    """Build the app. Tests can pass their own repository."""
    if repository is None:
        repository = build_repository(Settings())

    app = FastAPI(
        title="Catalog service",
        description="Search hiking trails in Slovenia.",
        version="0.1.0",
    )
    app.state.search_trails = SearchTrails(repository)
    app.state.get_trail = GetTrail(repository)
    app.state.import_trails = ImportTrails(repository)

    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(routes.router)
    return app


app = create_app()
