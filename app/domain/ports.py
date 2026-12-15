"""Ports: interfaces the use cases need. Adapters (in app/adapters) implement them."""

from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities import (
    ImportedTrail,
    Trail,
    TrailDetail,
    TrailSearchCriteria,
)


class TrailRepository(ABC):
    """Where trails are stored. The use cases don't know (or care) if it's memory or PostgreSQL."""

    @abstractmethod
    def search(self, criteria: TrailSearchCriteria) -> list[Trail]:
        """Return all trails matching the criteria, ordered by name."""

    @abstractmethod
    def get(self, trail_id: UUID) -> TrailDetail | None:
        """Return one trail with its track, or None if there is no trail with this id."""

    @abstractmethod
    def upsert(self, trails: list[ImportedTrail]) -> None:
        """Insert new trails and update known ones (same source + source_id), all or nothing.

        A trail that is updated keeps its id, so links to it (wishlists, plans) keep working.
        """

    @abstractmethod
    def is_available(self) -> bool:
        """Can the storage be used right now? Used by the readiness probe (R11)."""
