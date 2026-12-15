"""PostgreSQL implementation of the TrailRepository port."""

import json
from typing import Any
from uuid import UUID, uuid4

from geoalchemy2 import Geography
from sqlalchemy import ColumnElement, Row, cast, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.db.models import WGS84, TrailRow
from app.domain.entities import (
    Difficulty,
    GeoPoint,
    ImportedTrail,
    Trail,
    TrailDetail,
    TrailSearchCriteria,
)
from app.domain.ports import TrailRepository

# The columns a domain Trail needs (search and detail). The track is NOT in here: it can be
# big (hundreds of points), so only get() loads it.
# The start point is read as two plain numbers: in WGS 84, ST_X is the longitude and ST_Y the
# latitude (x/y = lon/lat, the same order as GeoJSON).
_TRAIL_COLUMNS = (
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


def _trail_fields(row: Row[Any]) -> dict[str, Any]:
    """Translate a database row (the _TRAIL_COLUMNS) into the fields of a domain Trail."""
    return {
        "id": row.id,
        "name": row.name,
        "region": row.region,
        "length_km": row.length_km,
        "ascent_m": row.ascent_m,
        "descent_m": row.descent_m,
        "difficulty": Difficulty(row.difficulty),
        "duration_min": row.duration_min,
        "start_point": GeoPoint(lat=row.start_lat, lon=row.start_lon),
    }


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


def _columns(trail: ImportedTrail) -> dict[str, Any]:
    """Translate an imported trail into column values of the trails table."""
    # GeoJSON wants [lon, lat] pairs. PostGIS parses the GeoJSON itself; ST_StartPoint takes
    # the first point of the track (the same rule as ImportedTrail.as_trail()).
    geojson = {
        "type": "LineString",
        "coordinates": [[point.lon, point.lat] for point in trail.track],
    }
    track = func.ST_SetSRID(func.ST_GeomFromGeoJSON(json.dumps(geojson)), WGS84)
    return {
        "source": trail.source,
        "source_id": trail.source_id,
        "name": trail.name,
        "region": trail.region,
        "length_km": trail.length_km,
        "ascent_m": trail.ascent_m,
        "descent_m": trail.descent_m,
        "difficulty": trail.difficulty.value,
        "duration_min": trail.duration_min,
        "track": track,
        "start_point": func.ST_StartPoint(track),
    }


class PostgresTrailRepository(TrailRepository):
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def search(self, criteria: TrailSearchCriteria) -> list[Trail]:
        stmt = (
            select(*_TRAIL_COLUMNS)
            .where(*_conditions(criteria))
            .order_by(TrailRow.name)
        )
        with self._session_factory() as session:
            rows = session.execute(stmt).all()
        return [Trail(**_trail_fields(row)) for row in rows]

    def get(self, trail_id: UUID) -> TrailDetail | None:
        # ST_AsGeoJSON turns the track into GeoJSON text:
        #   {"type":"LineString","coordinates":[[lon, lat], [lon, lat], ...]}
        stmt = select(
            *_TRAIL_COLUMNS, func.ST_AsGeoJSON(TrailRow.track).label("track_geojson")
        ).where(TrailRow.id == trail_id)
        with self._session_factory() as session:
            row = session.execute(stmt).one_or_none()
        if row is None:
            return None

        coordinates = json.loads(row.track_geojson)["coordinates"]
        track = tuple(GeoPoint(lat=lat, lon=lon) for lon, lat in coordinates)
        return TrailDetail(**_trail_fields(row), track=track)

    def upsert(self, trails: list[ImportedTrail]) -> None:
        # .begin(): open a session + transaction, COMMIT at the end (or ROLLBACK on an
        # exception), so either all trails are saved or none.
        with self._session_factory.begin() as session:
            for trail in trails:
                columns = _columns(trail)
                # INSERT ... ON CONFLICT (source, source_id) DO UPDATE SET ...
                # The new id is used only for an INSERT; on UPDATE the existing id stays
                # (it's not in set_), so links to a trail keep working after a re-import.
                stmt = (
                    insert(TrailRow)
                    .values(id=uuid4(), **columns)
                    .on_conflict_do_update(
                        constraint="uq_trails_source_source_id",
                        set_={**columns, "updated_at": func.now()},
                    )
                )
                session.execute(stmt)

    def is_available(self) -> bool:
        """Run the smallest possible query. Any database error (down, wrong password,
        network) means "not available"; the readiness probe turns that into a 503."""
        try:
            with self._session_factory() as session:
                session.execute(text("SELECT 1"))
            return True
        except SQLAlchemyError:
            return False
