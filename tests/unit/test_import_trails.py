"""Unit tests for the ImportTrails use case (in-memory repository, no database)."""

import pytest

from app.adapters.memory import InMemoryTrailRepository
from app.domain.entities import Difficulty, GeoPoint, ImportedTrail, TrailSearchCriteria
from app.domain.errors import InvalidTrail
from app.usecases.import_trails import ImportTrails

START = GeoPoint(lat=46.1165, lon=14.458)
TOP = GeoPoint(lat=46.1283, lon=14.4631)


def imported(source_id: str = "smarna", name: str = "Šmarna gora", track=(START, TOP)):
    return ImportedTrail(
        source="test",
        source_id=source_id,
        name=name,
        region="Osrednjeslovenska",
        length_km=2.5,
        ascent_m=360,
        descent_m=10,
        difficulty=Difficulty.EASY,
        duration_min=60,
        track=track,
    )


def setup() -> tuple[InMemoryTrailRepository, ImportTrails]:
    repository = InMemoryTrailRepository()
    return repository, ImportTrails(repository)


def test_imported_trail_can_be_found_and_starts_at_its_first_point():
    repository, import_trails = setup()

    count = import_trails.execute([imported()])

    assert count == 1
    [trail] = repository.search(TrailSearchCriteria())
    assert trail.name == "Šmarna gora"
    assert trail.start_point == START


def test_importing_again_updates_and_keeps_the_id():
    repository, import_trails = setup()
    import_trails.execute([imported()])
    [before] = repository.search(TrailSearchCriteria())

    import_trails.execute([imported(name="Šmarna gora (new name)")])

    [after] = repository.search(TrailSearchCriteria())
    assert after.name == "Šmarna gora (new name)"
    assert after.id == before.id


def test_track_with_one_point_is_rejected_and_nothing_is_saved():
    repository, import_trails = setup()

    with pytest.raises(InvalidTrail):
        import_trails.execute([imported("ok"), imported("bad", track=(START,))])

    assert repository.search(TrailSearchCriteria()) == []


def test_same_trail_twice_in_one_import_is_rejected():
    _, import_trails = setup()

    with pytest.raises(InvalidTrail):
        import_trails.execute([imported(), imported()])
