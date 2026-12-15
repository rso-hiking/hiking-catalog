"""Pydantic models for the HTTP API. They define the JSON shape and become the OpenAPI docs."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.domain.entities import Difficulty, GeoPoint, Trail, TrailDetail


class CamelModel(BaseModel):
    """Base for our JSON models: Python attributes stay snake_case, JSON uses camelCase
    (length_km -> lengthKm)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ErrorResponse(CamelModel):
    """Every error the API returns on purpose has this shape."""

    code: str = Field(
        description="Stable machine-readable code", examples=["TRAIL_NOT_FOUND"]
    )
    message: str = Field(
        description="Human-readable explanation",
        examples=["No trail with id 6f1c2a3e-1b7d-4c1a-9f2e-0a1b2c3d4e01."],
    )


class GeoPointOut(BaseModel):
    """A point in WGS 84 degrees, as named fields (no [lon, lat] vs [lat, lon] confusion)."""

    lat: float = Field(description="Latitude in degrees", examples=[46.1165])
    lon: float = Field(description="Longitude in degrees", examples=[14.458])

    @classmethod
    def from_entity(cls, point: GeoPoint) -> "GeoPointOut":
        return cls(lat=point.lat, lon=point.lon)


def _properties(trail: Trail) -> dict[str, Any]:
    """The descriptive fields of a trail (TrailPropertiesOut), from a domain Trail."""
    return {
        "name": trail.name,
        "region": trail.region,
        "length_km": trail.length_km,
        "ascent_m": trail.ascent_m,
        "descent_m": trail.descent_m,
        "difficulty": trail.difficulty,
        "duration_min": trail.duration_min,
    }


class TrailPropertiesOut(CamelModel):
    """What describes a trail. Also the "properties" of its GeoJSON Feature."""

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


class TrailOut(TrailPropertiesOut):
    """A hiking trail as returned by the search (without its track)."""

    id: UUID
    start_point: GeoPointOut = Field(
        description="Where the trail starts (the first point of its track)"
    )

    @classmethod
    def from_entity(cls, trail: Trail) -> "TrailOut":
        """Translate a domain Trail into the API representation."""
        return cls(
            id=trail.id,
            start_point=GeoPointOut.from_entity(trail.start_point),
            **_properties(trail),
        )


class TrailDetailOut(TrailOut):
    """One trail with its whole route."""

    track: list[GeoPointOut] = Field(
        description="The route in walking order; the first point is startPoint"
    )

    @classmethod
    def from_entity(cls, trail: TrailDetail) -> "TrailDetailOut":
        return cls(
            id=trail.id,
            start_point=GeoPointOut.from_entity(trail.start_point),
            track=[GeoPointOut.from_entity(point) for point in trail.track],
            **_properties(trail),
        )


class LineStringOut(BaseModel):
    """A GeoJSON LineString geometry."""

    type: Literal["LineString"] = "LineString"
    coordinates: list[tuple[float, float]] = Field(
        description="[longitude, latitude] pairs: GeoJSON order, the reverse of Leaflet's!",
        examples=[[[14.458, 46.1165], [14.4593, 46.12]]],
    )


class TrailFeatureOut(BaseModel):
    """One trail as a GeoJSON Feature (RFC 7946), the standard format of map tools: Leaflet,
    QGIS, geojson.io, ... can open it as it is."""

    type: Literal["Feature"] = "Feature"
    id: UUID
    geometry: LineStringOut
    properties: TrailPropertiesOut

    @classmethod
    def from_entity(cls, trail: TrailDetail) -> "TrailFeatureOut":
        return cls(
            id=trail.id,
            geometry=LineStringOut(
                coordinates=[(point.lon, point.lat) for point in trail.track]
            ),
            properties=TrailPropertiesOut(**_properties(trail)),
        )
