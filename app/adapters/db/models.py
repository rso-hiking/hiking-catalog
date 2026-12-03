"""Database tables of the catalog service (SQLAlchemy ORM models).

These classes describe the *database* shape. They are not the domain entities:
the repository translates rows into domain `Trail` objects, so the domain never sees SQL.
Alembic compares these models with the real database to generate migrations.
"""

import uuid
from datetime import datetime

from geoalchemy2 import Geometry, WKBElement
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# SRID 4326 = WGS 84, the coordinate system of GPS and GeoJSON (longitude/latitude in degrees).
WGS84 = 4326


class Base(DeclarativeBase):
    """Parent class of all tables; `Base.metadata` is the list of tables Alembic knows about."""


class TrailRow(Base):
    __tablename__ = "trails"
    __table_args__ = (
        # The same trail from the same source must not be imported twice
        # (the seed/import does an upsert on exactly these two columns).
        UniqueConstraint("source", "source_id", name="uq_trails_source_source_id"),
        CheckConstraint(
            "difficulty IN ('easy', 'moderate', 'hard')", name="ck_trails_difficulty"
        ),
        # GiST = the index type for geometry; makes "trails near this point" queries fast (Phase 2).
        Index("ix_trails_start_point", "start_point", postgresql_using="gist"),
    )

    # Mapped[X] -> NOT NULL column, Mapped[X | None] -> nullable column.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    region: Mapped[str] = mapped_column(String(100))
    length_km: Mapped[float]
    ascent_m: Mapped[int]
    descent_m: Mapped[int]
    difficulty: Mapped[str] = mapped_column(String(20))
    duration_min: Mapped[int]
    # spatial_index=False: GeoAlchemy2 would otherwise add an index on every geometry column
    # behind our back; we declare the one we need explicitly above.
    start_point: Mapped[WKBElement] = mapped_column(
        Geometry("POINT", srid=WGS84, spatial_index=False)
    )
    track: Mapped[WKBElement] = mapped_column(
        Geometry("LINESTRING", srid=WGS84, spatial_index=False)
    )
    source: Mapped[str] = mapped_column(String(50))  # e.g. "manual", "osm"
    source_id: Mapped[str] = mapped_column(String(100))  # the trail's id in that source
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
