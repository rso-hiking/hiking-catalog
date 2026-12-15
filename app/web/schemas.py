"""Pydantic models for the HTTP API. They define the JSON shape and become the OpenAPI docs."""

from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.domain.entities import Difficulty, GeoPoint, ImportedTrail, Trail, TrailDetail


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


class HealthOut(BaseModel):
    """Answer of the health endpoints."""

    status: Literal["ok", "unavailable"]
    checks: dict[str, Literal["ok", "down"]] | None = Field(
        default=None,
        description="Result per dependency (only /health/ready)",
        examples=[{"database": "ok"}],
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
    difficulty: Difficulty = Field(examples=["easy"])
    duration_min: int = Field(
        description="Estimated walking time in minutes, one way, without breaks",
        examples=[90],
    )


class TrailOut(TrailPropertiesOut):
    """A hiking trail as returned by the search (without its track)."""

    id: UUID = Field(
        description="The trail's id", examples=["6f1c2a3e-1b7d-4c1a-9f2e-0a1b2c3d4e01"]
    )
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
        description="The route in walking order; the first point is startPoint",
        examples=[[{"lat": 46.1165, "lon": 14.458}, {"lat": 46.12, "lon": 14.4593}]],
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
    id: UUID = Field(
        description="The trail's id", examples=["6f1c2a3e-1b7d-4c1a-9f2e-0a1b2c3d4e01"]
    )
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


# ---- import (request body = the same GeoJSON format as seed/trails.geojson) ----
# Maximum string lengths are the column sizes in app/adapters/db/models.py, so a too long
# name is a clear 422 here instead of a database error (500) later.

Longitude = Annotated[float, Field(ge=-180, le=180)]
Latitude = Annotated[float, Field(ge=-90, le=90)]


class TrailPropertiesIn(CamelModel):
    source: str = Field(
        min_length=1,
        max_length=50,
        description="Where the trail comes from",
        examples=["manual", "osm"],
    )
    source_id: str = Field(
        min_length=1,
        max_length=100,
        description="The trail's id at the source; source + sourceId identify a trail",
        examples=["smarna-gora-tacen"],
    )
    name: str = Field(min_length=1, max_length=200, examples=["Šmarna gora from Tacen"])
    region: str = Field(min_length=1, max_length=100, examples=["Osrednjeslovenska"])
    length_km: float = Field(gt=0, description="Length in km, one way", examples=[2.5])
    ascent_m: int = Field(ge=0, description="Ascent in metres", examples=[360])
    descent_m: int = Field(ge=0, description="Descent in metres", examples=[10])
    difficulty: Difficulty
    duration_min: int = Field(
        gt=0, description="Walking time in minutes, one way", examples=[60]
    )


class LineStringIn(BaseModel):
    type: Literal["LineString"]
    coordinates: list[tuple[Longitude, Latitude]] = Field(
        description="At least 2 [longitude, latitude] pairs (GeoJSON order, no elevation)",
        examples=[[[14.458, 46.1165], [14.4593, 46.12], [14.4631, 46.1283]]],
    )


class TrailFeatureIn(BaseModel):
    type: Literal["Feature"]
    geometry: LineStringIn
    properties: TrailPropertiesIn

    def to_entity(self) -> ImportedTrail:
        props = self.properties
        return ImportedTrail(
            source=props.source,
            source_id=props.source_id,
            name=props.name,
            region=props.region,
            length_km=props.length_km,
            ascent_m=props.ascent_m,
            descent_m=props.descent_m,
            difficulty=props.difficulty,
            duration_min=props.duration_min,
            track=tuple(
                GeoPoint(lat=lat, lon=lon) for lon, lat in self.geometry.coordinates
            ),
        )


class TrailFeatureCollectionIn(BaseModel):
    """Trails to import, as a GeoJSON FeatureCollection (one Feature per trail)."""

    # A complete example request for /docs ("Try it out" starts from it).
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {
                                "source": "manual",
                                "sourceId": "smarna-gora-tacen",
                                "name": "Šmarna gora from Tacen",
                                "region": "Osrednjeslovenska",
                                "lengthKm": 2.5,
                                "ascentM": 360,
                                "descentM": 10,
                                "difficulty": "easy",
                                "durationMin": 60,
                            },
                            "geometry": {
                                "type": "LineString",
                                "coordinates": [
                                    [14.458, 46.1165],
                                    [14.4593, 46.12],
                                    [14.4631, 46.1283],
                                ],
                            },
                        }
                    ],
                }
            ]
        }
    )

    type: Literal["FeatureCollection"]
    features: list[TrailFeatureIn]

    def to_entities(self) -> list[ImportedTrail]:
        return [feature.to_entity() for feature in self.features]


class ImportResultOut(CamelModel):
    imported: int = Field(
        description="How many trails were inserted or updated", examples=[6]
    )


# ---- config ----
class FeaturesOut(CamelModel):
    trail_import: bool = Field(
        description="POST /trails/import is allowed (feature flag FEATURE_TRAIL_IMPORT)",
        examples=[False],
    )
