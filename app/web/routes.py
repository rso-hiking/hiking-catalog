"""HTTP endpoints for trails. Thin layer: parse the request, call a use case, shape the response."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import JSONResponse

from app.domain.entities import Difficulty, GeoCircle, GeoPoint, TrailSearchCriteria
from app.usecases.get_trail import GetTrail
from app.usecases.import_trails import ImportTrails
from app.usecases.search_trails import SearchTrails
from app.web.errors import FeatureDisabled, InvalidRequest
from app.web.schemas import (
    ErrorResponse,
    ImportResultOut,
    TrailDetailOut,
    TrailFeatureCollectionIn,
    TrailFeatureOut,
    TrailOut,
)

# Every route here has parameters or a body, so every route can answer 422 (documented once,
# for all of them; FastAPI then doesn't add its own default 422 schema).
router = APIRouter(
    tags=["trails"],
    responses={
        422: {
            "model": ErrorResponse,
            "description": "Invalid parameters or body (code VALIDATION_ERROR)",
        }
    },
)


class GeoJSONResponse(JSONResponse):
    """JSON with the official GeoJSON media type, so tools know what they get."""

    media_type = "application/geo+json"


# The use cases built in main.py (stored on app.state), handed to the routes by Depends.
def search_trails_use_case(request: Request) -> SearchTrails:
    return request.app.state.search_trails


def get_trail_use_case(request: Request) -> GetTrail:
    return request.app.state.get_trail


def import_trails_use_case(request: Request) -> ImportTrails:
    """The import use case, but only if the feature flag allows it (else 403)."""
    if not request.app.state.settings.feature_trail_import:
        raise FeatureDisabled(
            "Trail import is switched off here (feature flag FEATURE_TRAIL_IMPORT)."
        )
    return request.app.state.import_trails


TrailId = Annotated[UUID, Path(description="The trail's id (from the search results)")]
NOT_FOUND = {404: {"model": ErrorResponse, "description": "No trail with this id"}}


def search_criteria(
    region: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=100,
            description="Only trails in this region (case-insensitive, exact name)",
            examples=["Julijske Alpe"],
        ),
    ] = None,
    difficulty: Annotated[
        Difficulty | None, Query(description="Only trails of this difficulty")
    ] = None,
    max_length_km: Annotated[
        float | None,
        Query(
            alias="maxLengthKm",
            gt=0,
            description="Only trails at most this long (km)",
            examples=[10],
        ),
    ] = None,
    max_ascent_m: Annotated[
        int | None,
        Query(
            alias="maxAscentM",
            ge=0,
            description="Only trails with at most this much ascent (m)",
            examples=[800],
        ),
    ] = None,
    max_duration_min: Annotated[
        int | None,
        Query(
            alias="maxDurationMin",
            gt=0,
            description="Only trails that take at most this long to walk (minutes)",
            examples=[180],
        ),
    ] = None,
    lat: Annotated[
        float | None,
        Query(
            ge=-90,
            le=90,
            description="Latitude of the search centre; use together with lon and radiusKm",
            examples=[46.05],
        ),
    ] = None,
    lon: Annotated[
        float | None,
        Query(
            ge=-180,
            le=180,
            description="Longitude of the search centre; use together with lat and radiusKm",
            examples=[14.51],
        ),
    ] = None,
    radius_km: Annotated[
        float | None,
        Query(
            alias="radiusKm",
            gt=0,
            le=500,
            description="Only trails that start at most this far from (lat, lon), in km",
            examples=[30],
        ),
    ] = None,
) -> TrailSearchCriteria:
    """Turn the query parameters into the domain's search criteria.

    FastAPI checks each parameter on its own (types, ranges) and answers 422 if one is wrong.
    The one rule it can't express per parameter, "lat, lon and radiusKm only together", is
    checked here.
    """
    near = (lat, lon, radius_km)
    if any(value is not None for value in near) and None in near:
        raise InvalidRequest("lat, lon and radiusKm must be given together")
    within = (
        GeoCircle(center=GeoPoint(lat=lat, lon=lon), radius_km=radius_km)
        if lat is not None and lon is not None and radius_km is not None
        else None
    )
    return TrailSearchCriteria(
        region=region,
        difficulty=difficulty,
        max_length_km=max_length_km,
        max_ascent_m=max_ascent_m,
        max_duration_min=max_duration_min,
        within=within,
    )


@router.get("/trails", summary="Search trails")
def search_trails(
    search: Annotated[SearchTrails, Depends(search_trails_use_case)],
    criteria: Annotated[TrailSearchCriteria, Depends(search_criteria)],
) -> list[TrailOut]:
    """Returns trails matching ALL given filters, ordered by name. Without filters, returns all
    trails. The results don't include the track (see GET /trails/{trail_id})."""
    return [TrailOut.from_entity(trail) for trail in search.execute(criteria)]


@router.get(
    "/trails/{trail_id}", summary="Get one trail with its track", responses=NOT_FOUND
)
def get_trail(
    get: Annotated[GetTrail, Depends(get_trail_use_case)], trail_id: TrailId
) -> TrailDetailOut:
    """All data of one trail, including its route as a list of points."""
    return TrailDetailOut.from_entity(get.execute(trail_id))


@router.get(
    "/trails/{trail_id}/geojson",
    summary="Get one trail as GeoJSON",
    response_class=GeoJSONResponse,
    responses=NOT_FOUND,
)
def get_trail_geojson(
    get: Annotated[GetTrail, Depends(get_trail_use_case)], trail_id: TrailId
) -> TrailFeatureOut:
    """The trail as a GeoJSON Feature (media type application/geo+json): the format map
    libraries and GIS tools read directly. Coordinates are [longitude, latitude]."""
    return TrailFeatureOut.from_entity(get.execute(trail_id))


@router.post(
    "/trails/import",
    summary="Import trails (admin)",
    responses={
        403: {
            "model": ErrorResponse,
            "description": "Import is switched off (feature flag FEATURE_TRAIL_IMPORT)",
        },
        422: {
            "model": ErrorResponse,
            "description": (
                "A trail breaks a rule (code INVALID_TRAIL; nothing was saved), "
                "or the body is not valid (code VALIDATION_ERROR)"
            ),
        },
    },
)
def import_trails(
    import_: Annotated[ImportTrails, Depends(import_trails_use_case)],
    body: TrailFeatureCollectionIn,
) -> ImportResultOut:
    """Insert new trails and update existing ones, identified by source + sourceId (upsert).
    Safe to repeat: the same file twice gives the same trails, with the same ids.
    All or nothing: if one trail is invalid, nothing is saved. Same format as the seed file."""
    return ImportResultOut(imported=import_.execute(body.to_entities()))
