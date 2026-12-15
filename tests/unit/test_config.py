"""Tests for app/config.py: where settings come from and which source wins."""

import pytest

from app.config import Settings


@pytest.fixture
def config_file(tmp_path, monkeypatch):
    """A YAML config file like the one the chart's ConfigMap mounts at /config/app.yaml."""
    path = tmp_path / "app.yaml"
    path.write_text("log_level: WARNING\nfeature_trail_import: true\n")
    monkeypatch.setenv("CONFIG_FILE", str(path))
    # Make sure the laptop's own environment doesn't decide these tests.
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    monkeypatch.delenv("FEATURE_TRAIL_IMPORT", raising=False)
    return path


def settings() -> Settings:
    # _env_file=None: ignore a .env file in the repo, so only env vars + YAML + defaults count.
    return Settings(_env_file=None)


def test_defaults_without_any_config(monkeypatch, tmp_path):
    monkeypatch.setenv("CONFIG_FILE", str(tmp_path / "missing.yaml"))
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    monkeypatch.delenv("FEATURE_TRAIL_IMPORT", raising=False)

    assert settings().log_level == "INFO"
    assert settings().feature_trail_import is False


def test_values_come_from_the_yaml_file(config_file):
    assert settings().log_level == "WARNING"
    assert settings().feature_trail_import is True


def test_environment_variable_wins_over_the_yaml_file(config_file, monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("FEATURE_TRAIL_IMPORT", "false")

    assert settings().log_level == "DEBUG"
    assert settings().feature_trail_import is False


def test_invalid_value_fails_at_startup(config_file, monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "LOUD")

    with pytest.raises(ValueError):
        settings()
