"""Tests for the HTTP layer: routing, query parameters and JSON shape (in-process, no real server)."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.adapters.memory import InMemoryTrailRepository
from app.domain.entities import Difficulty, GeoPoint, Trail
from app.main import create_app

TRAIL = Trail(
    id=uuid4(),
    name="Test trail",
    region="Test region",
    length_km=5.0,
    ascent_m=200,
    descent_m=20,
    difficulty=Difficulty.MODERATE,
    duration_min=120,
    start_point=GeoPoint(lat=46.1165, lon=14.458),
)

client = TestClient(create_app(InMemoryTrailRepository([TRAIL])))


def count(**params) -> int:
    """How many trails GET /trails returns for these query parameters."""
    response = client.get("/trails", params=params)
    assert response.status_code == 200
    return len(response.json())


def test_trails_returns_camel_case_json():
    response = client.get("/trails")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": str(TRAIL.id),
            "name": "Test trail",
            "region": "Test region",
            "lengthKm": 5.0,
            "ascentM": 200,
            "descentM": 20,
            "difficulty": "moderate",
            "durationMin": 120,
            "startPoint": {"lat": 46.1165, "lon": 14.458},
        }
    ]


def test_max_length_query_parameter_filters():
    assert count(maxLengthKm=4) == 0
    assert count(maxLengthKm=5) == 1


def test_other_filters_are_read_from_camel_case_parameters():
    assert count(region="test REGION") == 1
    assert count(region="Other") == 0
    assert count(difficulty="moderate") == 1
    assert count(difficulty="easy") == 0
    assert count(maxAscentM=199) == 0
    assert count(maxDurationMin=120) == 1


def test_near_filter():
    # TRAIL starts at Šmarna gora, about 8 km north of Ljubljana's centre.
    assert count(lat=46.0569, lon=14.5058, radiusKm=15) == 1
    assert count(lat=46.0569, lon=14.5058, radiusKm=5) == 0


@pytest.mark.parametrize(
    "params",
    [
        {"maxLengthKm": 0},
        {"difficulty": "extreme"},
        {"maxAscentM": -1},
        {"lat": 95, "lon": 14, "radiusKm": 10},
        {"lat": 46.05, "lon": 14.51},  # radiusKm missing
        {"radiusKm": 10},  # lat and lon missing
    ],
)
def test_invalid_filters_are_rejected(params):
    response = client.get("/trails", params=params)

    assert response.status_code == 422


def test_health_live():
    assert client.get("/health/live").json() == {"status": "ok"}
