"""PostgreSQL implementation of the TrailRepository port."""

from geoalchemy2 import Geography
from sqlalchemy import ColumnElement, cast, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.db.models import WGS84, TrailRow
from app.domain.entities import Difficulty, GeoPoint, Trail, TrailSearchCriteria
from app.domain.ports import TrailRepository


def _conditions(criteria: TrailSearchCriteria) -> list[ColumnElement[bool]]:
    """The same rules as TrailSearchCriteria.matches(), as SQL WHERE conditions.

    The database does the filtering, so we never load trails we would throw away.
    Every value is sent as a bound parameter (never pasted into the SQL text), which is
    what protects us against SQL injection.
    """
    conditions: list[ColumnElement[bool]] = []
    if criteria.region is not None:
        conditions.append(func.lower(TrailRow.region) == criteria.region.lower())
    if criteria.difficulty is not None:
        conditions.append(TrailRow.difficulty == criteria.difficulty.value)
    if criteria.max_length_km is not None:
        conditions.append(TrailRow.length_km <= criteria.max_length_km)
    if criteria.max_ascent_m is not None:
        conditions.append(TrailRow.ascent_m <= criteria.max_ascent_m)
    if criteria.max_duration_min is not None:
        conditions.append(TrailRow.duration_min <= criteria.max_duration_min)
    if criteria.within is not None:
        center = criteria.within.center
        # ST_MakePoint takes (x, y) = (longitude, latitude).
        center_point = func.ST_SetSRID(func.ST_MakePoint(center.lon, center.lat), WGS84)
        # ST_DWithin(a, b, d): "is a at most d away from b?". On the geometry type d would be
        # in degrees; cast to geography, PostGIS measures in METRES on the Earth's surface.
        # (Note: the GiST index is on the geometry column, so this cast doesn't use it. With
        # a few dozen trails a full scan is faster anyway; with thousands we'd add an index
        # on (start_point::geography).)
        conditions.append(
            func.ST_DWithin(
                cast(TrailRow.start_point, Geography),
                cast(center_point, Geography),
                criteria.within.radius_km * 1000,
            )
        )
    return conditions


class PostgresTrailRepository(TrailRepository):
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def search(self, criteria: TrailSearchCriteria) -> list[Trail]:
        # Select only the columns the domain Trail needs. The track can be big
        # (hundreds of points), so we don't load it for a list.
        # The start point is read as two plain numbers: in WGS 84, ST_X is the longitude
        # and ST_Y the latitude (x/y = lon/lat, the same order as GeoJSON).
        stmt = (
            select(
                TrailRow.id,
                TrailRow.name,
                TrailRow.region,
                TrailRow.length_km,
                TrailRow.ascent_m,
                TrailRow.descent_m,
                TrailRow.difficulty,
                TrailRow.duration_min,
                func.ST_Y(TrailRow.start_point).label("start_lat"),
                func.ST_X(TrailRow.start_point).label("start_lon"),
            )
            .where(*_conditions(criteria))
            .order_by(TrailRow.name)
        )

        with self._session_factory() as session:
            rows = session.execute(stmt).all()

        return [
            Trail(
                id=row.id,
                name=row.name,
                region=row.region,
                length_km=row.length_km,
                ascent_m=row.ascent_m,
                descent_m=row.descent_m,
                difficulty=Difficulty(row.difficulty),
                duration_min=row.duration_min,
                start_point=GeoPoint(lat=row.start_lat, lon=row.start_lon),
            )
            for row in rows
        ]
