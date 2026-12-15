"""Business errors. The web layer (app/web/errors.py) maps each one to an HTTP status."""

from uuid import UUID


class DomainError(Exception):
    """Base class: every business error has a stable machine-readable code."""

    code = "DOMAIN_ERROR"


class TrailNotFound(DomainError):
    code = "TRAIL_NOT_FOUND"

    def __init__(self, trail_id: UUID) -> None:
        super().__init__(f"No trail with id {trail_id}.")


class InvalidTrail(DomainError):
    """A trail that cannot be imported (e.g. a track with only one point)."""

    code = "INVALID_TRAIL"
