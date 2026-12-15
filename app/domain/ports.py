"""Ports: interfaces the use cases need. Adapters (in app/adapters) implement them."""

from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities import Trail, TrailDetail, TrailSearchCriteria


class TrailRepository(ABC):
    """Where trails are stored. The use cases don't know (or care) if it's memory or PostgreSQL."""

    @abstractmethod
    def search(self, criteria: TrailSearchCriteria) -> list[Trail]:
        """Return all trails matching the criteria, ordered by name."""

    @abstractmethod
    def get(self, trail_id: UUID) -> TrailDetail | None:
        """Return one trail with its track, or None if there is no trail with this id."""
