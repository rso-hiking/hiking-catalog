"""Tests for the HTTP layer: routing, query parameters and JSON shape (in-process, no real server)."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.adapters.memory import InMemoryTrailRepository
from app.domain.entities import Difficulty, GeoPoint, TrailDetail
from app.main import create_app

TRAIL = TrailDetail(
    id=uuid4(),
    name="Test trail",
    region="Test region",
    length_km=5.0,
    ascent_m=200,
    descent_m=20,
    difficulty=Difficulty.MODERATE,
    duration_min=120,
    start_point=GeoPoint(lat=46.1165, lon=14.458),
    track=(GeoPoint(lat=46.1165, lon=14.458), GeoPoint(lat=46.12, lon=14.4593)),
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
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_validation_error_message_names_the_parameter():
    response = client.get("/trails", params={"maxLengthKm": 0})

    assert response.json() == {
        "code": "VALIDATION_ERROR",
        "message": "query.maxLengthKm: Input should be greater than 0",
    }


def test_trail_detail_includes_the_track():
    response = client.get(f"/trails/{TRAIL.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Test trail"
    assert body["durationMin"] == 120
    assert body["track"] == [
        {"lat": 46.1165, "lon": 14.458},
        {"lat": 46.12, "lon": 14.4593},
    ]


def test_trail_geojson_is_a_feature_with_lon_lat_coordinates():
    response = client.get(f"/trails/{TRAIL.id}/geojson")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/geo+json"
    assert response.json() == {
        "type": "Feature",
        "id": str(TRAIL.id),
        "geometry": {
            "type": "LineString",
            # GeoJSON order: [longitude, latitude]
            "coordinates": [[14.458, 46.1165], [14.4593, 46.12]],
        },
        "properties": {
            "name": "Test trail",
            "region": "Test region",
            "lengthKm": 5.0,
            "ascentM": 200,
            "descentM": 20,
            "difficulty": "moderate",
            "durationMin": 120,
        },
    }


@pytest.mark.parametrize("path", ["/trails/{id}", "/trails/{id}/geojson"])
def test_unknown_trail_gives_404_with_error_body(path):
    unknown = "00000000-0000-0000-0000-000000000000"

    response = client.get(path.format(id=unknown))

    assert response.status_code == 404
    assert response.json() == {
        "code": "TRAIL_NOT_FOUND",
        "message": f"No trail with id {unknown}.",
    }


def test_trail_id_must_be_a_uuid():
    assert client.get("/trails/not-a-uuid").status_code == 422


def test_health_live():
    assert client.get("/health/live").json() == {"status": "ok"}


def test_health_ready_when_storage_is_available():
    assert client.get("/health/ready").json() == {
        "status": "ok",
        "checks": {"database": "ok"},
    }


class BrokenRepository(InMemoryTrailRepository):
    """Behaves like a repository whose database is down."""

    def is_available(self) -> bool:
        return False


def test_health_ready_is_503_when_the_database_is_down():
    broken = TestClient(create_app(BrokenRepository()))

    response = broken.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "checks": {"database": "down"}}
    # Liveness doesn't check the database: the process itself is fine.
    assert broken.get("/health/live").status_code == 200
