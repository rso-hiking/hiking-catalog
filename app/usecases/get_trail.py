"""Use case: show one trail with its whole route."""

from uuid import UUID

from app.domain.entities import TrailDetail
from app.domain.errors import TrailNotFound
from app.domain.ports import TrailRepository


class GetTrail:
    def __init__(self, repository: TrailRepository) -> None:
        self._repository = repository

    def execute(self, trail_id: UUID) -> TrailDetail:
        """Raises TrailNotFound if the id is unknown (the web layer turns it into a 404)."""
        trail = self._repository.get(trail_id)
        if trail is None:
            raise TrailNotFound(trail_id)
        return trail
