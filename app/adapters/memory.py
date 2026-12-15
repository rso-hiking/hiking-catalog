"""In-memory TrailRepository: for unit tests and quick local runs without a database."""

from collections.abc import Iterable
from uuid import UUID, uuid4

from app.domain.entities import (
    Difficulty,
    GeoPoint,
    ImportedTrail,
    Trail,
    TrailDetail,
    TrailSearchCriteria,
)
from app.domain.ports import TrailRepository


class InMemoryTrailRepository(TrailRepository):
    def __init__(self, trails: Iterable[TrailDetail] = ()) -> None:
        self._trails: dict[UUID, TrailDetail] = {trail.id: trail for trail in trails}
        # (source, source_id) -> our id, for trails added with upsert().
        self._ids: dict[tuple[str, str], UUID] = {}

    def search(self, criteria: TrailSearchCriteria) -> list[Trail]:
        found = [trail for trail in self._trails.values() if criteria.matches(trail)]
        return sorted(found, key=lambda trail: trail.name)

    def get(self, trail_id: UUID) -> TrailDetail | None:
        return self._trails.get(trail_id)

    def upsert(self, trails: list[ImportedTrail]) -> None:
        for trail in trails:
            # Known (source, source_id): keep its id. New: give it one.
            trail_id = self._ids.setdefault((trail.source, trail.source_id), uuid4())
            self._trails[trail_id] = trail.as_trail(trail_id)

    def is_available(self) -> bool:
        return True  # memory is always there


def _track(*lon_lat: tuple[float, float]) -> tuple[GeoPoint, ...]:
    """Points written as [lon, lat] like in seed/trails.geojson, turned into GeoPoints."""
    return tuple(GeoPoint(lat=lat, lon=lon) for lon, lat in lon_lat)


# Sample data (approximate values), used when DATABASE_URL is not set (see app/main.py).
# The tracks are short versions of the same trails in seed/trails.geojson.
_SMARNA_GORA = _track(
    (14.458, 46.1165), (14.4593, 46.12), (14.4609, 46.1236), (14.4631, 46.1283)
)
_VELIKA_PLANINA = _track(
    (14.6458, 46.2692), (14.644, 46.276), (14.642, 46.284), (14.6388, 46.296)
)
_TRIGLAV = _track(
    (13.923234, 46.345451),
    (13.881435, 46.354056),
    (13.859544, 46.358263),
    (13.836643, 46.378232),
)

SAMPLE_TRAILS: list[TrailDetail] = [
    TrailDetail(
        id=UUID("6f1c2a3e-1b7d-4c1a-9f2e-0a1b2c3d4e01"),
        name="Šmarna gora from Tacen",
        region="Osrednjeslovenska",
        length_km=2.5,
        ascent_m=350,
        descent_m=10,
        difficulty=Difficulty.EASY,
        duration_min=60,
        start_point=_SMARNA_GORA[0],
        track=_SMARNA_GORA,
    ),
    TrailDetail(
        id=UUID("6f1c2a3e-1b7d-4c1a-9f2e-0a1b2c3d4e02"),
        name="Velika planina from Kranjski Rak",
        region="Kamniško-Savinjske Alpe",
        length_km=6.0,
        ascent_m=300,
        descent_m=50,
        difficulty=Difficulty.EASY,
        duration_min=100,
        start_point=_VELIKA_PLANINA[0],
        track=_VELIKA_PLANINA,
    ),
    TrailDetail(
        id=UUID("6f1c2a3e-1b7d-4c1a-9f2e-0a1b2c3d4e03"),
        name="Triglav from Rudno polje",
        region="Julijske Alpe",
        length_km=20.0,
        ascent_m=1600,
        descent_m=100,
        difficulty=Difficulty.HARD,
        duration_min=540,
        start_point=_TRIGLAV[0],
        track=_TRIGLAV,
    ),
]
