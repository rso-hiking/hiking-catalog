"""HTTP endpoints for trails. Thin layer: parse the request, call a use case, shape the response."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.domain.entities import TrailSearchCriteria
from app.usecases.search_trails import SearchTrails
from app.web.schemas import TrailOut

router = APIRouter(tags=["trails"])


def get_search_trails(request: Request) -> SearchTrails:
    """Hand the route the use case built in main.py (stored on app.state)."""
    return request.app.state.search_trails


@router.get("/trails", summary="Search trails")
def search_trails(
    search: Annotated[SearchTrails, Depends(get_search_trails)],
    max_length_km: Annotated[
        float | None,
        Query(
            alias="maxLengthKm",
            gt=0,
            description="Only trails at most this long (km)",
            examples=[10],
        ),
    ] = None,
) -> list[TrailOut]:
    """Returns trails matching the filters, ordered by name. Without filters, returns all trails."""
    criteria = TrailSearchCriteria(max_length_km=max_length_km)
    return [TrailOut.from_entity(trail) for trail in search.execute(criteria)]
