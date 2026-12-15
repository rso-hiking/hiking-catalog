"""Tests for POST /trails/import (in-process, in-memory repository)."""

from fastapi.testclient import TestClient

from app.adapters.memory import InMemoryTrailRepository
from app.config import Settings
from app.main import create_app


def feature(source_id: str = "smarna", coordinates=None, difficulty: str = "easy"):
    """One trail in the GeoJSON format of seed/trails.geojson."""
    return {
        "type": "Feature",
        "properties": {
            "source": "test",
            "sourceId": source_id,
            "name": "Šmarna gora",
            "region": "Osrednjeslovenska",
            "lengthKm": 2.5,
            "ascentM": 360,
            "descentM": 10,
            "difficulty": difficulty,
            "durationMin": 60,
        },
        "geometry": {
            "type": "LineString",
            "coordinates": coordinates or [[14.458, 46.1165], [14.4631, 46.1283]],
        },
    }


def collection(*features):
    return {"type": "FeatureCollection", "features": list(features)}


def new_client(import_enabled: bool = True) -> TestClient:
    """A fresh app with an empty catalog for every test (imports change the data)."""
    settings = Settings(_env_file=None, feature_trail_import=import_enabled)
    return TestClient(create_app(InMemoryTrailRepository(), settings))


def test_import_then_search_finds_the_trail():
    client = new_client()

    response = client.post("/trails/import", json=collection(feature()))

    assert response.status_code == 200
    assert response.json() == {"imported": 1}
    [trail] = client.get("/trails").json()
    assert trail["name"] == "Šmarna gora"
    assert trail["startPoint"] == {"lat": 46.1165, "lon": 14.458}


def test_import_twice_keeps_one_trail():
    client = new_client()

    client.post("/trails/import", json=collection(feature()))
    client.post("/trails/import", json=collection(feature()))

    assert len(client.get("/trails").json()) == 1


def test_rule_violation_gives_422_error_body():
    client = new_client()
    one_point = feature(coordinates=[[14.458, 46.1165]])

    response = client.post("/trails/import", json=collection(one_point))

    assert response.status_code == 422
    assert response.json()["code"] == "INVALID_TRAIL"
    assert client.get("/trails").json() == []


def test_wrong_format_gives_422():
    client = new_client()

    assert (
        client.post(
            "/trails/import", json=collection(feature(difficulty="hrad"))
        ).status_code
        == 422
    )
    assert client.post("/trails/import", json={"features": []}).status_code == 422


def test_import_is_refused_when_the_feature_flag_is_off():
    client = new_client(import_enabled=False)

    response = client.post("/trails/import", json=collection(feature()))

    assert response.status_code == 403
    assert response.json()["code"] == "FEATURE_DISABLED"
    assert client.get("/trails").json() == []


def test_features_endpoint_shows_the_flag():
    assert new_client(import_enabled=True).get("/config/features").json() == {
        "trailImport": True
    }
    assert new_client(import_enabled=False).get("/config/features").json() == {
        "trailImport": False
    }
