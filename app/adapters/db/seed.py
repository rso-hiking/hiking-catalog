"""Load trails from a GeoJSON file into the database.

Idempotent: running it twice gives the same result as running it once. A trail is identified
by (source, sourceId); if it already exists it is updated (and keeps its id), otherwise inserted.

Usage:  uv run python -m app.adapters.db.seed [path]     (default: seed/trails.geojson)
"""

import json
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.db.models import WGS84, TrailRow
from app.adapters.db.session import create_db_engine, create_session_factory
from app.config import Settings
from app.domain.entities import Difficulty

DEFAULT_PATH = Path("seed/trails.geojson")


def read_features(path: Path) -> list[dict[str, Any]]:
    """Return the features (one per trail) of a GeoJSON FeatureCollection."""
    return json.loads(path.read_text(encoding="utf-8"))["features"]


def _columns(feature: dict[str, Any]) -> dict[str, Any]:
    """Translate one GeoJSON feature into column values of the trails table."""
    props = feature["properties"]
    # PostGIS parses the GeoJSON geometry itself; ST_StartPoint takes the first point of the track.
    track = func.ST_SetSRID(
        func.ST_GeomFromGeoJSON(json.dumps(feature["geometry"])), WGS84
    )
    return {
        "source": props["source"],
        "source_id": props["sourceId"],
        "name": props["name"],
        "region": props["region"],
        "length_km": props["lengthKm"],
        "ascent_m": props["ascentM"],
        "descent_m": props["descentM"],
        # Difficulty(...) fails loudly on a typo like "hrad" instead of storing it.
        "difficulty": Difficulty(props["difficulty"]).value,
        "duration_min": props["durationMin"],
        "track": track,
        "start_point": func.ST_StartPoint(track),
    }


def upsert_trails(
    session_factory: sessionmaker[Session], features: list[dict[str, Any]]
) -> int:
    """Insert or update every feature, all in one transaction. Returns the number of trails."""
    # .begin(): open a session + transaction, COMMIT at the end (or ROLLBACK on an exception),
    # so either all trails are saved or none.
    with session_factory.begin() as session:
        for feature in features:
            columns = _columns(feature)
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
    return len(features)


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH
    database_url = Settings().database_url
    if not database_url:
        sys.exit("DATABASE_URL is not set (see .env.example)")

    engine = create_db_engine(database_url)
    count = upsert_trails(create_session_factory(engine), read_features(path))
    print(f"Upserted {count} trails from {path}")


if __name__ == "__main__":
    main()
