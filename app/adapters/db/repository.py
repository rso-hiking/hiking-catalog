"""PostgreSQL implementation of the TrailRepository port."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.db.models import TrailRow
from app.domain.entities import Difficulty, GeoPoint, Trail, TrailSearchCriteria
from app.domain.ports import TrailRepository


class PostgresTrailRepository(TrailRepository):
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def search(self, criteria: TrailSearchCriteria) -> list[Trail]:
        # Select only the columns the domain Trail needs. The track can be big
        # (hundreds of points), so we don't load it for a list.
        # The start point is read as two plain numbers: in WGS 84, ST_X is the longitude
        # and ST_Y the latitude (x/y = lon/lat, the same order as GeoJSON).
        stmt = select(
            TrailRow.id,
            TrailRow.name,
            TrailRow.region,
            TrailRow.length_km,
            TrailRow.ascent_m,
            TrailRow.difficulty,
            func.ST_Y(TrailRow.start_point).label("start_lat"),
            func.ST_X(TrailRow.start_point).label("start_lon"),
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
                start_point=GeoPoint(lat=row.start_lat, lon=row.start_lon),
            )
            for row in rows
        ]
