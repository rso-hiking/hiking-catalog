"""All configuration of the catalog service, in one place (R14).

Every setting can come from several places. When the same setting is in more than one, the
FIRST source in this list wins:

  1. environment variables (case-insensitive: LOG_LEVEL -> log_level). In Kubernetes the
     secret ones (DATABASE_URL) come from a Secret, and are environment variables too.
  2. a `.env` file in the current folder (only for local runs; never in the image)
  3. the YAML file /config/app.yaml (in Kubernetes: mounted from the chart's ConfigMap).
     Another path can be given with the CONFIG_FILE environment variable.
  4. the defaults below

Settings are read once, when the app starts. After a change, restart the pods (the chart
does this by itself on `helm upgrade`, see helm/templates/deployment.yaml).
"""

import os
from typing import Literal

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

DEFAULT_CONFIG_FILE = "/config/app.yaml"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str | None = Field(
        default=None,
        description=(
            "SQLAlchemy URL of the catalog database, e.g. "
            "postgresql+psycopg://catalog:catalog@localhost:5432/catalog. "
            "If unset, the service uses in-memory sample trails. Secret (contains a password)."
        ),
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO",
        description="How much the service logs. DEBUG also logs every search.",
    )
    feature_trail_import: bool = Field(
        default=False,
        description=(
            "Feature flag: allow POST /trails/import. Off in prod until the API gateway checks "
            "for an admin login (Phase 3); while off, the endpoint answers 403."
        ),
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """pydantic-settings asks this which sources to read, and in which order (first wins).

        We keep its usual sources and add the YAML file after the environment, so an
        environment variable can always override the file. A missing file is simply skipped.
        """
        yaml_file = os.environ.get("CONFIG_FILE", DEFAULT_CONFIG_FILE)
        return (
            init_settings,  # Settings(log_level=...) in code: only used by tests
            env_settings,
            dotenv_settings,
            YamlConfigSettingsSource(settings_cls, yaml_file=yaml_file),
            file_secret_settings,
        )
