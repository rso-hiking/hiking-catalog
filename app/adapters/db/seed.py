"""Load trails from a GeoJSON file into the database (a small command-line program).

It reads the file with the same models as POST /trails/import and saves the trails with the
same use case (ImportTrails), so the seed file and the API follow exactly the same rules.
Like app/main.py, this is an entry point that wires the layers together, which is why it may
import from app.web as well as from the adapters.

Idempotent: running it twice gives the same result as running it once. A trail is identified
by (source, sourceId); if it already exists it is updated (and keeps its id), otherwise inserted.

Usage:  uv run python -m app.adapters.db.seed [path]     (default: seed/trails.geojson)
"""

import sys
from pathlib import Path

from app.adapters.db.repository import PostgresTrailRepository
from app.adapters.db.session import create_db_engine, create_session_factory
from app.config import Settings
from app.domain.entities import ImportedTrail
from app.usecases.import_trails import ImportTrails
from app.web.schemas import TrailFeatureCollectionIn

DEFAULT_PATH = Path("seed/trails.geojson")


def read_trails(path: Path) -> list[ImportedTrail]:
    """Read and check a GeoJSON FeatureCollection file (fails loudly on a typo like "hrad")."""
    collection = TrailFeatureCollectionIn.model_validate_json(path.read_bytes())
    return collection.to_entities()


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH
    database_url = Settings().database_url
    if not database_url:
        sys.exit("DATABASE_URL is not set (see .env.example)")

    engine = create_db_engine(database_url)
    repository = PostgresTrailRepository(create_session_factory(engine))
    count = ImportTrails(repository).execute(read_trails(path))
    print(f"Upserted {count} trails from {path}")


if __name__ == "__main__":
    main()
