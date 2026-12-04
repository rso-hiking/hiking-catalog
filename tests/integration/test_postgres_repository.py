"""Integration tests: PostgresTrailRepository, the migration and the seed against a real PostgreSQL.

They need a separate, throwaway database (the tests empty the trails table!). Skipped unless
TEST_DATABASE_URL is set, so `uv run pytest` works without Docker. See README "Tests".
"""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text

from app.adapters.db.models import TrailRow
from app.adapters.db.repository import PostgresTrailRepository
from app.adapters.db.seed import read_features, upsert_trails
from app.adapters.db.session import create_db_engine, create_session_factory
from app.domain.entities import GeoPoint, TrailSearchCriteria

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
REPO_ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="set TEST_DATABASE_URL to run database tests"
)


@pytest.fixture(scope="module")
def session_factory():
    # Run the real migrations, the same way `alembic upgrade head` does.
    # migrations/env.py reads DATABASE_URL, so point it at the test database for this block.
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", TEST_DATABASE_URL)
        command.upgrade(Config(str(REPO_ROOT / "alembic.ini")), "head")

    engine = create_db_engine(TEST_DATABASE_URL)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def empty_table(session_factory):
    """Every test starts with an empty trails table."""
    with session_factory.begin() as session:
        session.execute(text("TRUNCATE trails"))


def feature(source_id: str, name: str, length_km: float) -> dict:
    """A minimal GeoJSON feature, in the same format as seed/trails.geojson."""
    return {
        "type": "Feature",
        "properties": {
            "source": "test",
            "sourceId": source_id,
            "name": name,
            "region": "Test region",
            "lengthKm": length_km,
            "ascentM": 100,
            "descentM": 0,
            "difficulty": "easy",
            "durationMin": 60,
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [[14.50, 46.05], [14.51, 46.06]],
        },
    }


SHORT = feature("short", "Short", 2.0)
MEDIUM = feature("medium", "Medium", 8.0)
LONG = feature("long", "Long", 20.0)


def names(trails) -> list[str]:
    return [trail.name for trail in trails]


def test_search_without_filter_returns_all_sorted_by_name(session_factory):
    upsert_trails(session_factory, [SHORT, LONG, MEDIUM])

    result = PostgresTrailRepository(session_factory).search(TrailSearchCriteria())

    assert names(result) == ["Long", "Medium", "Short"]


def test_max_length_filter_is_inclusive(session_factory):
    # Same rule as TrailSearchCriteria.matches() in the domain: length <= max.
    upsert_trails(session_factory, [SHORT, MEDIUM, LONG])

    result = PostgresTrailRepository(session_factory).search(
        TrailSearchCriteria(max_length_km=8.0)
    )

    assert names(result) == ["Medium", "Short"]


def test_start_point_is_first_point_of_track(session_factory):
    # GeoJSON stores [lon, lat]; the first point of SHORT's track is [14.50, 46.05].
    # Checks that lat and lon don't get swapped on the way through PostGIS.
    upsert_trails(session_factory, [SHORT])

    [trail] = PostgresTrailRepository(session_factory).search(TrailSearchCriteria())

    assert trail.start_point == GeoPoint(lat=46.05, lon=14.50)


def test_upsert_twice_updates_instead_of_duplicating(session_factory):
    upsert_trails(session_factory, [SHORT])
    renamed = feature("short", "Short (renamed)", 2.0)  # same source + sourceId

    upsert_trails(session_factory, [renamed])

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(TrailRow)) == 1
    result = PostgresTrailRepository(session_factory).search(TrailSearchCriteria())
    assert names(result) == ["Short (renamed)"]


def test_seed_file_loads(session_factory):
    features = read_features(REPO_ROOT / "seed" / "trails.geojson")

    count = upsert_trails(session_factory, features)

    assert count == len(features) > 0
    result = PostgresTrailRepository(session_factory).search(TrailSearchCriteria())
    assert len(result) == count
