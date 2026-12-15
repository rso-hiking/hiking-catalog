"""Core business objects of the catalog. Pure Python: no FastAPI, Pydantic or SQL here."""

import math
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

# Mean radius of the Earth. The haversine formula below treats the Earth as a sphere with this
# radius; PostGIS uses the exact ellipsoid, so the two can differ by up to ~0.5 % (a few metres
# on a 1 km radius), which doesn't matter for "trails near me".
EARTH_RADIUS_KM = 6371.0088


class Difficulty(StrEnum):
    """How demanding a trail is: easy, moderate or hard."""

    EASY = "easy"
    MODERATE = "moderate"
    HARD = "hard"


@dataclass(frozen=True)
class GeoPoint:
    """A point on Earth in WGS 84 degrees (the coordinate system of GPS)."""

    lat: float
    lon: float

    def distance_km(self, other: "GeoPoint") -> float:
        """Distance along the Earth's surface ("as the crow flies"), haversine formula."""
        lat1, lon1, lat2, lon2 = map(
            math.radians, (self.lat, self.lon, other.lat, other.lon)
        )
        h = (
            math.sin((lat2 - lat1) / 2) ** 2
            + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
        )
        return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


@dataclass(frozen=True)
class GeoCircle:
    """An area on the map: everything within radius_km of center ("near me")."""

    center: GeoPoint
    radius_km: float

    def contains(self, point: GeoPoint) -> bool:
        return self.center.distance_km(point) <= self.radius_km


@dataclass(frozen=True)
class Trail:
    id: UUID
    name: str
    region: str
    length_km: float
    ascent_m: int
    descent_m: int
    difficulty: Difficulty
    duration_min: int
    start_point: GeoPoint


@dataclass(frozen=True)
class TrailDetail(Trail):
    """A trail together with its whole route: what the detail page and the map need.

    Search results don't need the track, so the Postgres repository loads it only here.
    """

    # The route as points in walking order; the first one is the start point.
    track: tuple[GeoPoint, ...]


@dataclass(frozen=True)
class ImportedTrail:
    """A trail as it comes from a source (our seed file, OpenStreetMap, ...).

    It has no id of ours yet: a source identifies its trails by source_id, and (source,
    source_id) is how we recognise a trail we already have when it is imported again.
    """

    source: str
    source_id: str
    name: str
    region: str
    length_km: float
    ascent_m: int
    descent_m: int
    difficulty: Difficulty
    duration_min: int
    track: tuple[GeoPoint, ...]

    def as_trail(self, trail_id: UUID) -> TrailDetail:
        """The stored trail. Rule: a trail starts at the first point of its track."""
        return TrailDetail(
            id=trail_id,
            name=self.name,
            region=self.region,
            length_km=self.length_km,
            ascent_m=self.ascent_m,
            descent_m=self.descent_m,
            difficulty=self.difficulty,
            duration_min=self.duration_min,
            start_point=self.track[0],
            track=self.track,
        )


@dataclass(frozen=True)
class TrailSearchCriteria:
    """What the user is searching for. A field set to None means "don't filter on it".

    All given filters must match (AND). Lengths, ascents and durations are maximums and
    inclusive (a 10 km trail matches max_length_km=10).
    """

    region: str | None = None
    difficulty: Difficulty | None = None
    max_length_km: float | None = None
    max_ascent_m: int | None = None
    max_duration_min: int | None = None
    # Only trails that START inside this circle.
    within: GeoCircle | None = None

    def matches(self, trail: Trail) -> bool:
        """The business rule for "does this trail fit the search?".

        Kept in the domain so every repository implements the same rule
        (the in-memory one calls this; the Postgres one translates it to SQL).
        """
        return all(
            [
                # Region names are compared case-insensitively ("julijske alpe" works too).
                self.region is None or trail.region.lower() == self.region.lower(),
                self.difficulty is None or trail.difficulty == self.difficulty,
                self.max_length_km is None or trail.length_km <= self.max_length_km,
                self.max_ascent_m is None or trail.ascent_m <= self.max_ascent_m,
                self.max_duration_min is None
                or trail.duration_min <= self.max_duration_min,
                self.within is None or self.within.contains(trail.start_point),
            ]
        )
