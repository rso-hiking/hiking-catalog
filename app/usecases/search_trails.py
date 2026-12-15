"""Use case: search the trail catalog."""

import logging

from app.domain.entities import Trail, TrailSearchCriteria
from app.domain.ports import TrailRepository

logger = logging.getLogger(__name__)


class SearchTrails:
    """Find trails that match the user's criteria.

    The repository is passed in (dependency injection), so tests can give it
    an in-memory repository and production a PostgreSQL one.
    """

    def __init__(self, repository: TrailRepository) -> None:
        self._repository = repository

    def execute(self, criteria: TrailSearchCriteria) -> list[Trail]:
        trails = self._repository.search(criteria)
        # Only visible with LOG_LEVEL=DEBUG (one line per search would be too much in prod).
        logger.debug("Search %s found %d trails", criteria, len(trails))
        return trails
