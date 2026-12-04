"""Unit tests for the SearchTrails use case (no web server, no database)."""

from uuid import uuid4

from app.adapters.memory import InMemoryTrailRepository
from app.domain.entities import Difficulty, GeoPoint, Trail, TrailSearchCriteria
from app.usecases.search_trails import SearchTrails


def make_trail(name: str, length_km: float) -> Trail:
    return Trail(
        id=uuid4(),
        name=name,
        region="Test region",
        length_km=length_km,
        ascent_m=100,
        difficulty=Difficulty.EASY,
        start_point=GeoPoint(lat=46.0, lon=14.5),
    )


SHORT = make_trail("Short", 2.0)
MEDIUM = make_trail("Medium", 8.0)
LONG = make_trail("Long", 20.0)


def make_use_case(*trails: Trail) -> SearchTrails:
    return SearchTrails(InMemoryTrailRepository(trails))


def test_without_filter_returns_all_trails_sorted_by_name():
    result = make_use_case(SHORT, LONG, MEDIUM).execute(TrailSearchCriteria())

    assert result == [LONG, MEDIUM, SHORT]


def test_max_length_excludes_longer_trails():
    result = make_use_case(SHORT, MEDIUM, LONG).execute(
        TrailSearchCriteria(max_length_km=10)
    )

    assert result == [MEDIUM, SHORT]


def test_max_length_is_inclusive():
    result = make_use_case(SHORT, MEDIUM).execute(
        TrailSearchCriteria(max_length_km=8.0)
    )

    assert MEDIUM in result


def test_no_match_returns_empty_list():
    result = make_use_case(MEDIUM, LONG).execute(TrailSearchCriteria(max_length_km=1))

    assert result == []
