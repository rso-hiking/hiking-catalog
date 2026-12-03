"""All configuration of the catalog service, in one place (R14).

Values come from environment variables (case-insensitive: DATABASE_URL -> database_url).
For local runs they can also come from a `.env` file in the repo root; real environment
variables win over `.env`. In Docker/Kubernetes we only use environment variables.
"""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str | None = Field(
        default=None,
        description=(
            "SQLAlchemy URL of the catalog database, e.g. "
            "postgresql+psycopg://catalog:catalog@localhost:5432/catalog. "
            "If unset, the service uses in-memory sample trails."
        ),
    )
