"""Use case: import trails from a source (the seed file, the admin import endpoint)."""

import logging

from app.domain.entities import ImportedTrail
from app.domain.errors import InvalidTrail
from app.domain.ports import TrailRepository

logger = logging.getLogger(__name__)


class ImportTrails:
    """Idempotent: importing the same trails twice gives the same result as importing once."""

    def __init__(self, repository: TrailRepository) -> None:
        self._repository = repository

    def execute(self, trails: list[ImportedTrail]) -> int:
        """Check the whole batch first, then save it. Returns the number of trails saved.

        Raises InvalidTrail (and saves nothing) if any trail breaks a rule.
        """
        seen: set[tuple[str, str]] = set()
        for trail in trails:
            key = (trail.source, trail.source_id)
            if len(trail.track) < 2:
                raise InvalidTrail(
                    f"Trail {trail.source}/{trail.source_id}: a track needs at least 2 points."
                )
            if key in seen:
                raise InvalidTrail(
                    f"Trail {trail.source}/{trail.source_id} is in the import twice."
                )
            seen.add(key)

        self._repository.upsert(trails)
        logger.info("Imported %d trails", len(trails))
        return len(trails)
