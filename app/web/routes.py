"""HTTP endpoints for trails. Thin layer: parse the request, call a use case, shape the response."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.domain.entities import Difficulty, GeoCircle, GeoPoint, TrailSearchCriteria
from app.usecases.search_trails import SearchTrails
from app.web.schemas import TrailOut

router = APIRouter(tags=["trails"])


def get_search_trails(request: Request) -> SearchTrails:
    """Hand the route the use case built in main.py (stored on app.state)."""
    return request.app.state.search_trails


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
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="lat, lon and radiusKm must be given together",
        )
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
    search: Annotated[SearchTrails, Depends(get_search_trails)],
    criteria: Annotated[TrailSearchCriteria, Depends(search_criteria)],
) -> list[TrailOut]:
    """Returns trails matching ALL given filters, ordered by name. Without filters, returns all trails."""
    return [TrailOut.from_entity(trail) for trail in search.execute(criteria)]
