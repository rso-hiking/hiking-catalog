"""Checks on the generated API documentation (/openapi.json, shown at /docs). R5."""

from app.adapters.memory import InMemoryTrailRepository
from app.main import create_app

spec = create_app(InMemoryTrailRepository()).openapi()
paths = spec["paths"]


def ref(response: dict, media_type: str = "application/json") -> str:
    return response["content"][media_type]["schema"]["$ref"]


def test_errors_are_documented_with_our_error_model():
    error_model = "#/components/schemas/ErrorResponse"
    assert ref(paths["/trails"]["get"]["responses"]["422"]) == error_model
    assert ref(paths["/trails/{trail_id}"]["get"]["responses"]["404"]) == error_model
    assert ref(paths["/trails/import"]["post"]["responses"]["403"]) == error_model
    # FastAPI's default validation error model is replaced everywhere.
    assert "HTTPValidationError" not in spec["components"]["schemas"]


def test_geojson_endpoint_documents_its_media_type():
    responses = paths["/trails/{trail_id}/geojson"]["get"]["responses"]

    assert "application/geo+json" in responses["200"]["content"]


def test_every_endpoint_has_a_summary_and_a_tag():
    for path, operations in paths.items():
        for method, operation in operations.items():
            assert operation.get("summary"), f"{method.upper()} {path} has no summary"
            assert operation.get("tags"), f"{method.upper()} {path} has no tag"
