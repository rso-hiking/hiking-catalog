"""In-memory TrailRepository: for unit tests and quick local runs without a database."""

from collections.abc import Iterable
from uuid import UUID

from app.domain.entities import Difficulty, Trail, TrailSearchCriteria
from app.domain.ports import TrailRepository


class InMemoryTrailRepository(TrailRepository):
    def __init__(self, trails: Iterable[Trail] = ()) -> None:
        self._trails: dict[UUID, Trail] = {trail.id: trail for trail in trails}

    def search(self, criteria: TrailSearchCriteria) -> list[Trail]:
        found = [trail for trail in self._trails.values() if criteria.matches(trail)]
        return sorted(found, key=lambda trail: trail.name)


# Sample data (approximate values), used when DATABASE_URL is not set (see app/main.py).
SAMPLE_TRAILS: list[Trail] = [
    Trail(
        id=UUID("6f1c2a3e-1b7d-4c1a-9f2e-0a1b2c3d4e01"),
        name="Šmarna gora from Tacen",
        region="Osrednjeslovenska",
        length_km=2.5,
        ascent_m=350,
        difficulty=Difficulty.EASY,
    ),
    Trail(
        id=UUID("6f1c2a3e-1b7d-4c1a-9f2e-0a1b2c3d4e02"),
        name="Velika planina from Kranjski Rak",
        region="Kamniško-Savinjske Alpe",
        length_km=6.0,
        ascent_m=300,
        difficulty=Difficulty.EASY,
    ),
    Trail(
        id=UUID("6f1c2a3e-1b7d-4c1a-9f2e-0a1b2c3d4e03"),
        name="Triglav from Rudno polje",
        region="Julijske Alpe",
        length_km=20.0,
        ascent_m=1600,
        difficulty=Difficulty.HARD,
    ),
]
