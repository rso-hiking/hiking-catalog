"""Pydantic models for the HTTP API. They define the JSON shape and become the OpenAPI docs."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.domain.entities import Difficulty, Trail


class TrailOut(BaseModel):
    """A hiking trail as returned by the API (JSON fields are camelCase)."""

    # Python attributes stay snake_case; JSON uses camelCase (length_km -> lengthKm).
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: UUID
    name: str = Field(examples=["Šmarna gora from Tacen"])
    region: str = Field(examples=["Osrednjeslovenska"])
    length_km: float = Field(description="Total length in kilometres", examples=[6.5])
    ascent_m: int = Field(description="Total ascent in metres", examples=[450])
    difficulty: Difficulty

    @classmethod
    def from_entity(cls, trail: Trail) -> "TrailOut":
        """Translate a domain Trail into the API representation."""
        return cls(
            id=trail.id,
            name=trail.name,
            region=trail.region,
            length_km=trail.length_km,
            ascent_m=trail.ascent_m,
            difficulty=trail.difficulty,
        )
