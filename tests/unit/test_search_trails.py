"""Unit tests for the SearchTrails use case and the search rules (no web server, no database)."""

from uuid import uuid4

import pytest

from app.adapters.memory import InMemoryTrailRepository
from app.domain.entities import (
    Difficulty,
    GeoCircle,
    GeoPoint,
    TrailDetail,
    TrailSearchCriteria,
)
from app.usecases.search_trails import SearchTrails

LJUBLJANA = GeoPoint(lat=46.0569, lon=14.5058)


def make_trail(
    name: str,
    length_km: float,
    *,
    region: str = "Test region",
    ascent_m: int = 100,
    difficulty: Difficulty = Difficulty.EASY,
    duration_min: int = 60,
    start_point: GeoPoint = LJUBLJANA,
) -> TrailDetail:
    return TrailDetail(
        id=uuid4(),
        name=name,
        region=region,
        length_km=length_km,
        ascent_m=ascent_m,
        descent_m=0,
        difficulty=difficulty,
        duration_min=duration_min,
        start_point=start_point,
        track=(start_point, GeoPoint(lat=start_point.lat + 0.01, lon=start_point.lon)),
    )


SHORT = make_trail("Short", 2.0)
MEDIUM = make_trail("Medium", 8.0)
LONG = make_trail("Long", 20.0)


def make_use_case(*trails: TrailDetail) -> SearchTrails:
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


def test_region_is_case_insensitive():
    alps = make_trail("Alps", 5, region="Julijske Alpe")

    result = make_use_case(alps, SHORT).execute(
        TrailSearchCriteria(region="julijske alpe")
    )

    assert result == [alps]


def test_difficulty_filter():
    hard = make_trail("Hard", 5, difficulty=Difficulty.HARD)

    result = make_use_case(hard, SHORT).execute(
        TrailSearchCriteria(difficulty=Difficulty.HARD)
    )

    assert result == [hard]


def test_max_ascent_and_max_duration_are_inclusive():
    steep = make_trail("Steep", 5, ascent_m=1200, duration_min=240)
    flat = make_trail("Flat", 5, ascent_m=50, duration_min=60)
    use_case = make_use_case(steep, flat)

    assert use_case.execute(TrailSearchCriteria(max_ascent_m=50)) == [flat]
    assert use_case.execute(TrailSearchCriteria(max_duration_min=60)) == [flat]


def test_all_filters_must_match():
    hard_short = make_trail("Hard short", 3, difficulty=Difficulty.HARD)
    hard_long = make_trail("Hard long", 15, difficulty=Difficulty.HARD)

    result = make_use_case(hard_short, hard_long, SHORT).execute(
        TrailSearchCriteria(difficulty=Difficulty.HARD, max_length_km=10)
    )

    assert result == [hard_short]


def test_one_degree_of_latitude_is_about_111_km():
    distance = GeoPoint(lat=46.0, lon=14.0).distance_km(GeoPoint(lat=47.0, lon=14.0))

    assert distance == pytest.approx(111.2, abs=0.1)


def test_within_keeps_only_trails_starting_inside_the_circle():
    # Kranj is about 25 km from Ljubljana, Maribor about 100 km.
    kranj = make_trail("Kranj", 5, start_point=GeoPoint(lat=46.2389, lon=14.3556))
    maribor = make_trail("Maribor", 5, start_point=GeoPoint(lat=46.5547, lon=15.6459))
    near_ljubljana = GeoCircle(center=LJUBLJANA, radius_km=30)

    result = make_use_case(kranj, maribor).execute(
        TrailSearchCriteria(within=near_ljubljana)
    )

    assert result == [kranj]
