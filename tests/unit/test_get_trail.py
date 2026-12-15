"""Unit tests for the GetTrail use case."""

from uuid import uuid4

import pytest

from app.adapters.memory import SAMPLE_TRAILS, InMemoryTrailRepository
from app.domain.errors import TrailNotFound
from app.usecases.get_trail import GetTrail

get_trail = GetTrail(InMemoryTrailRepository(SAMPLE_TRAILS))


def test_returns_the_trail_with_its_track():
    wanted = SAMPLE_TRAILS[0]

    trail = get_trail.execute(wanted.id)

    assert trail == wanted
    assert trail.track[0] == trail.start_point


def test_unknown_id_raises_trail_not_found():
    with pytest.raises(TrailNotFound):
        get_trail.execute(uuid4())
