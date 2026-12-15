"""Integration tests: PostgresTrailRepository, the migration and the seed against a real PostgreSQL.

They need a separate, throwaway database (the tests empty the trails table!). Skipped unless
TEST_DATABASE_URL is set, so `uv run pytest` works without Docker. See README "Tests".
"""

import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text

from app.adapters.db.models import TrailRow
from app.adapters.db.repository import PostgresTrailRepository
from app.adapters.db.seed import read_features, upsert_trails
from app.adapters.db.session import create_db_engine, create_session_factory
from app.adapters.memory import InMemoryTrailRepository
from app.domain.entities import (
    Difficulty,
    GeoCircle,
    GeoPoint,
    TrailSearchCriteria,
)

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


def feature(
    source_id: str,
    name: str,
    length_km: float,
    *,
    region: str = "Test region",
    ascent_m: int = 100,
    difficulty: str = "easy",
    duration_min: int = 60,
    start: tuple[float, float] = (14.50, 46.05),
) -> dict:
    """A minimal GeoJSON feature, in the same format as seed/trails.geojson.

    start is [lon, lat] (GeoJSON order); the track goes from there 1 km or so north-east.
    """
    lon, lat = start
    return {
        "type": "Feature",
        "properties": {
            "source": "test",
            "sourceId": source_id,
            "name": name,
            "region": region,
            "lengthKm": length_km,
            "ascentM": ascent_m,
            "descentM": 0,
            "difficulty": difficulty,
            "durationMin": duration_min,
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [[lon, lat], [lon + 0.01, lat + 0.01]],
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


def test_get_returns_the_track_in_order(session_factory):
    upsert_trails(session_factory, [SHORT])
    repository = PostgresTrailRepository(session_factory)
    [found] = repository.search(TrailSearchCriteria())

    trail = repository.get(found.id)

    # SHORT's track in GeoJSON is [[14.50, 46.05], [14.51, 46.06]] ([lon, lat]).
    assert trail is not None
    assert trail.track == (
        GeoPoint(lat=46.05, lon=14.50),
        GeoPoint(lat=46.06, lon=14.51),
    )
    assert trail.start_point == trail.track[0]


def test_get_unknown_id_returns_none(session_factory):
    assert PostgresTrailRepository(session_factory).get(uuid4()) is None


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


# Search criteria that the SQL version and the domain version (matches()) must agree on.
LJUBLJANA = GeoPoint(lat=46.0569, lon=14.5058)
CRITERIA = [
    TrailSearchCriteria(region="julijske alpe"),
    TrailSearchCriteria(difficulty=Difficulty.HARD),
    TrailSearchCriteria(max_ascent_m=500),
    TrailSearchCriteria(max_duration_min=120),
    TrailSearchCriteria(within=GeoCircle(center=LJUBLJANA, radius_km=30)),
    TrailSearchCriteria(difficulty=Difficulty.HARD, max_length_km=10),
]


@pytest.mark.parametrize("criteria", CRITERIA)
def test_sql_filters_agree_with_the_domain_rule(session_factory, criteria):
    upsert_trails(
        session_factory,
        [
            # starts in Ljubljana
            feature("a", "Easy city walk", 3, ascent_m=50, duration_min=45),
            # starts in Kranj, ~23 km from Ljubljana
            feature(
                "b",
                "Hard near Kranj",
                8,
                ascent_m=900,
                difficulty="hard",
                duration_min=200,
                start=(14.3556, 46.2389),
            ),
            # starts in the Julian Alps, ~60 km from Ljubljana
            feature(
                "c",
                "Alpine",
                15,
                region="Julijske Alpe",
                ascent_m=1600,
                difficulty="hard",
                duration_min=420,
                start=(13.95, 46.346),
            ),
        ],
    )
    postgres = PostgresTrailRepository(session_factory)
    # The in-memory repository applies TrailSearchCriteria.matches() to the same trails.
    memory = InMemoryTrailRepository(postgres.search(TrailSearchCriteria()))

    # Compared as sets: the two adapters sort names with different collations.
    from_sql = set(names(postgres.search(criteria)))
    assert from_sql == set(names(memory.search(criteria)))
    assert from_sql, "every case should find at least one trail"
