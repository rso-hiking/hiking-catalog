"""Tests for the HTTP layer: routing, query parameters and JSON shape (in-process, no real server)."""

from uuid import uuid4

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
    difficulty=Difficulty.MODERATE,
    start_point=GeoPoint(lat=46.1165, lon=14.458),
)

client = TestClient(create_app(InMemoryTrailRepository([TRAIL])))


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
            "difficulty": "moderate",
            "startPoint": {"lat": 46.1165, "lon": 14.458},
        }
    ]


def test_max_length_query_parameter_filters():
    assert client.get("/trails", params={"maxLengthKm": 4}).json() == []
    assert len(client.get("/trails", params={"maxLengthKm": 5}).json()) == 1


def test_non_positive_max_length_is_rejected():
    response = client.get("/trails", params={"maxLengthKm": 0})

    assert response.status_code == 422


def test_health_live():
    assert client.get("/health/live").json() == {"status": "ok"}
