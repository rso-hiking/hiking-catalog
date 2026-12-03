"""Use case: search the trail catalog."""

from app.domain.entities import Trail, TrailSearchCriteria
from app.domain.ports import TrailRepository


class SearchTrails:
    """Find trails that match the user's criteria.

    The repository is passed in (dependency injection), so tests can give it
    an in-memory repository and production a PostgreSQL one.
    """

    def __init__(self, repository: TrailRepository) -> None:
        self._repository = repository

    def execute(self, criteria: TrailSearchCriteria) -> list[Trail]:
        return self._repository.search(criteria)
