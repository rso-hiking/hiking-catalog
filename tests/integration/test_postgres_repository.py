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
from app.adapters.db.seed import read_trails
from app.adapters.db.session import create_db_engine, create_session_factory
from app.adapters.memory import InMemoryTrailRepository
from app.domain.entities import (
    Difficulty,
    GeoCircle,
    GeoPoint,
    ImportedTrail,
    TrailSearchCriteria,
)
from app.usecases.import_trails import ImportTrails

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


# Where test trails start unless a test says otherwise (a module constant, because a
# GeoPoint(...) call as a default value would be created only once, when Python reads the def).
DEFAULT_START = GeoPoint(lat=46.05, lon=14.50)


def trail(
    source_id: str,
    name: str,
    length_km: float,
    *,
    region: str = "Test region",
    ascent_m: int = 100,
    difficulty: Difficulty = Difficulty.EASY,
    duration_min: int = 60,
    start: GeoPoint = DEFAULT_START,
) -> ImportedTrail:
    """A trail to import; its track goes from start about 1 km to the north-east."""
    return ImportedTrail(
        source="test",
        source_id=source_id,
        name=name,
        region=region,
        length_km=length_km,
        ascent_m=ascent_m,
        descent_m=0,
        difficulty=difficulty,
        duration_min=duration_min,
        track=(start, GeoPoint(lat=start.lat + 0.01, lon=start.lon + 0.01)),
    )


def save(session_factory, *trails: ImportedTrail) -> None:
    PostgresTrailRepository(session_factory).upsert(list(trails))


SHORT = trail("short", "Short", 2.0)
MEDIUM = trail("medium", "Medium", 8.0)
LONG = trail("long", "Long", 20.0)


def names(trails) -> list[str]:
    return [trail.name for trail in trails]


def test_search_without_filter_returns_all_sorted_by_name(session_factory):
    save(session_factory, SHORT, LONG, MEDIUM)

    result = PostgresTrailRepository(session_factory).search(TrailSearchCriteria())

    assert names(result) == ["Long", "Medium", "Short"]


def test_max_length_filter_is_inclusive(session_factory):
    # Same rule as TrailSearchCriteria.matches() in the domain: length <= max.
    save(session_factory, SHORT, MEDIUM, LONG)

    result = PostgresTrailRepository(session_factory).search(
        TrailSearchCriteria(max_length_km=8.0)
    )

    assert names(result) == ["Medium", "Short"]


def test_start_point_is_first_point_of_track(session_factory):
    # The track goes into PostGIS as GeoJSON ([lon, lat]) and the start point comes back
    # from ST_X/ST_Y: checks that lat and lon don't get swapped on the way.
    save(session_factory, SHORT)

    [trail] = PostgresTrailRepository(session_factory).search(TrailSearchCriteria())

    assert trail.start_point == GeoPoint(lat=46.05, lon=14.50)


def test_get_returns_the_track_in_order(session_factory):
    save(session_factory, SHORT)
    repository = PostgresTrailRepository(session_factory)
    [found] = repository.search(TrailSearchCriteria())

    trail = repository.get(found.id)

    assert trail is not None
    assert trail.track == (
        GeoPoint(lat=46.05, lon=14.50),
        GeoPoint(lat=46.06, lon=14.51),
    )
    assert trail.start_point == trail.track[0]


def test_is_available_with_a_working_database(session_factory):
    assert PostgresTrailRepository(session_factory).is_available()


def test_is_not_available_when_nothing_listens():
    # Port 1: nothing listens there, so connecting fails at once ("connection refused").
    engine = create_db_engine(
        "postgresql+psycopg://catalog:catalog@localhost:1/catalog"
    )

    assert not PostgresTrailRepository(create_session_factory(engine)).is_available()


def test_get_unknown_id_returns_none(session_factory):
    assert PostgresTrailRepository(session_factory).get(uuid4()) is None


def test_upsert_twice_updates_instead_of_duplicating(session_factory):
    save(session_factory, SHORT)
    repository = PostgresTrailRepository(session_factory)
    [before] = repository.search(TrailSearchCriteria())
    renamed = trail("short", "Short (renamed)", 2.0)  # same source + sourceId

    save(session_factory, renamed)

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(TrailRow)) == 1
    [after] = repository.search(TrailSearchCriteria())
    assert after.name == "Short (renamed)"
    assert after.id == before.id  # the id stays, so links to the trail keep working


def test_seed_file_loads(session_factory):
    trails = read_trails(REPO_ROOT / "seed" / "trails.geojson")

    count = ImportTrails(PostgresTrailRepository(session_factory)).execute(trails)

    assert count == len(trails) > 0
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
    save(
        session_factory,
        # starts in Ljubljana
        trail("a", "Easy city walk", 3, ascent_m=50, duration_min=45),
        # starts in Kranj, ~23 km from Ljubljana
        trail(
            "b",
            "Hard near Kranj",
            8,
            ascent_m=900,
            difficulty=Difficulty.HARD,
            duration_min=200,
            start=GeoPoint(lat=46.2389, lon=14.3556),
        ),
        # starts in the Julian Alps, ~60 km from Ljubljana
        trail(
            "c",
            "Alpine",
            15,
            region="Julijske Alpe",
            ascent_m=1600,
            difficulty=Difficulty.HARD,
            duration_min=420,
            start=GeoPoint(lat=46.346, lon=13.95),
        ),
    )
    postgres = PostgresTrailRepository(session_factory)
    # The in-memory repository applies TrailSearchCriteria.matches() to the same trails
    # (search only, so plain Trails without a track are enough here).
    memory = InMemoryTrailRepository(postgres.search(TrailSearchCriteria()))

    # Compared as sets: the two adapters sort names with different collations.
    from_sql = set(names(postgres.search(criteria)))
    assert from_sql == set(names(memory.search(criteria)))
    assert from_sql, "every case should find at least one trail"
