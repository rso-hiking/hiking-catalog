"""Database connection setup: the engine (connection pool) and the session factory."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def create_db_engine(database_url: str) -> Engine:
    """One engine per process. It keeps a pool of open connections and reuses them.

    pool_pre_ping: check a pooled connection before using it, so a database restart
    doesn't make the next request fail with "connection closed".
    Creating the engine does not connect yet; the first query does.
    """
    return create_engine(database_url, pool_pre_ping=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """A factory for short-lived sessions (one per repository call / unit of work)."""
    return sessionmaker(bind=engine, expire_on_commit=False)
