"""Core business objects of the catalog. Pure Python: no FastAPI, Pydantic or SQL here."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class Difficulty(StrEnum):
    EASY = "easy"
    MODERATE = "moderate"
    HARD = "hard"


@dataclass(frozen=True)
class GeoPoint:
    """A point on Earth in WGS 84 degrees (the coordinate system of GPS)."""

    lat: float
    lon: float


@dataclass(frozen=True)
class Trail:
    id: UUID
    name: str
    region: str
    length_km: float
    ascent_m: int
    difficulty: Difficulty
    start_point: GeoPoint


@dataclass(frozen=True)
class TrailSearchCriteria:
    """What the user is searching for. A field set to None means "don't filter on it"."""

    max_length_km: float | None = None

    def matches(self, trail: Trail) -> bool:
        """The business rule for "does this trail fit the search?".

        Kept in the domain so every repository implements the same rule
        (the in-memory one calls this; the Postgres one will translate it to SQL).
        """
        if self.max_length_km is None:
            return True
        return trail.length_km <= self.max_length_km
