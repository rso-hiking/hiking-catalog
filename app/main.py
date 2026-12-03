"""Catalog service entry point (Step 1.1: walking skeleton).

Trails are hard-coded for now; Step 1.2 moves them behind a repository port
and a use case, Step 1.3 replaces them with PostgreSQL/PostGIS.
"""

from uuid import UUID

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class Trail(BaseModel):
    """A hiking trail as returned by the API (JSON fields are camelCase)."""

    # Python attributes stay snake_case; JSON uses camelCase (length_km -> lengthKm).
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: UUID
    name: str
    region: str
    length_km: float = Field(description="Total length in kilometres", examples=[6.5])
    ascent_m: int = Field(description="Total ascent in metres", examples=[450])
    difficulty: str = Field(description="easy | moderate | hard", examples=["moderate"])


# Sample data (approximate values), replaced by the database in Step 1.3.
TRAILS: list[Trail] = [
    Trail(
        id=UUID("6f1c2a3e-1b7d-4c1a-9f2e-0a1b2c3d4e01"),
        name="Šmarna gora from Tacen",
        region="Osrednjeslovenska",
        length_km=2.5,
        ascent_m=350,
        difficulty="easy",
    ),
    Trail(
        id=UUID("6f1c2a3e-1b7d-4c1a-9f2e-0a1b2c3d4e02"),
        name="Velika planina from Kranjski Rak",
        region="Kamniško-Savinjske Alpe",
        length_km=6.0,
        ascent_m=300,
        difficulty="easy",
    ),
    Trail(
        id=UUID("6f1c2a3e-1b7d-4c1a-9f2e-0a1b2c3d4e03"),
        name="Triglav from Rudno polje",
        region="Julijske Alpe",
        length_km=20.0,
        ascent_m=1600,
        difficulty="hard",
    ),
]

app = FastAPI(
    title="Catalog service",
    description="Search hiking trails in Slovenia.",
    version="0.1.0",
)


@app.get("/health/live", summary="Liveness probe", tags=["health"])
def health_live() -> dict[str, str]:
    """Returns 200 while the process is running (used by Kubernetes later)."""
    return {"status": "ok"}


@app.get("/trails", summary="List trails", tags=["trails"])
def list_trails() -> list[Trail]:
    """Returns all trails (hard-coded in Step 1.1)."""
    return TRAILS
