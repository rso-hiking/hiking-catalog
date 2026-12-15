"""Pydantic models for the HTTP API. They define the JSON shape and become the OpenAPI docs."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.domain.entities import Difficulty, GeoPoint, Trail


class GeoPointOut(BaseModel):
    """A point in WGS 84 degrees, as named fields (no [lon, lat] vs [lat, lon] confusion)."""

    lat: float = Field(description="Latitude in degrees", examples=[46.1165])
    lon: float = Field(description="Longitude in degrees", examples=[14.458])

    @classmethod
    def from_entity(cls, point: GeoPoint) -> "GeoPointOut":
        return cls(lat=point.lat, lon=point.lon)


class TrailOut(BaseModel):
    """A hiking trail as returned by the API (JSON fields are camelCase)."""

    # Python attributes stay snake_case; JSON uses camelCase (length_km -> lengthKm).
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    id: UUID
    name: str = Field(examples=["Šmarna gora from Tacen"])
    region: str = Field(examples=["Osrednjeslovenska"])
    length_km: float = Field(description="Total length in kilometres", examples=[6.5])
    ascent_m: int = Field(description="Total ascent in metres", examples=[450])
    descent_m: int = Field(description="Total descent in metres", examples=[60])
    difficulty: Difficulty
    duration_min: int = Field(
        description="Estimated walking time in minutes, one way, without breaks",
        examples=[90],
    )
    start_point: GeoPointOut = Field(
        description="Where the trail starts (the first point of its track)"
    )

    @classmethod
    def from_entity(cls, trail: Trail) -> "TrailOut":
        """Translate a domain Trail into the API representation."""
        return cls(
            id=trail.id,
            name=trail.name,
            region=trail.region,
            length_km=trail.length_km,
            ascent_m=trail.ascent_m,
            descent_m=trail.descent_m,
            difficulty=trail.difficulty,
            duration_min=trail.duration_min,
            start_point=GeoPointOut.from_entity(trail.start_point),
        )
