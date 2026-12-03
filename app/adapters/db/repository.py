"""PostgreSQL implementation of the TrailRepository port."""

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.db.models import TrailRow
from app.domain.entities import Difficulty, Trail, TrailSearchCriteria
from app.domain.ports import TrailRepository


class PostgresTrailRepository(TrailRepository):
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def search(self, criteria: TrailSearchCriteria) -> list[Trail]:
        # Select only the columns the domain Trail needs. The geometry columns can be big
        # (a track has hundreds of points), so we don't load them for a list.
        stmt = select(
            TrailRow.id,
            TrailRow.name,
            TrailRow.region,
            TrailRow.length_km,
            TrailRow.ascent_m,
            TrailRow.difficulty,
        ).order_by(TrailRow.name)

        # The same rule as TrailSearchCriteria.matches(), but run by the database
        # (WHERE length_km <= :max), so we never load trails we would throw away.
        if criteria.max_length_km is not None:
            stmt = stmt.where(TrailRow.length_km <= criteria.max_length_km)

        with self._session_factory() as session:
            rows = session.execute(stmt).all()

        return [
            Trail(
                id=row.id,
                name=row.name,
                region=row.region,
                length_km=row.length_km,
                ascent_m=row.ascent_m,
                difficulty=Difficulty(row.difficulty),
            )
            for row in rows
        ]
