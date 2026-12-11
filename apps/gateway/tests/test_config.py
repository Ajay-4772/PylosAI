"""Unit tests for typed gateway configuration."""

import pytest
from pydantic import ValidationError

from pylosai.config import Settings, get_settings
from pylosai.main import create_app


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings should provide safe development defaults."""
    for key in (
        "PYLOSAI_ENV",
        "PYLOSAI_LOG_LEVEL",
        "PYLOSAI_HOST",
        "PYLOSAI_PORT",
        "PYLOSAI_SECRET_KEY",
        "PYLOSAI_DATABASE_URL",
        "PYLOSAI_REDIS_URL",
    ):
        monkeypatch.delenv(key, raising=False)

    settings = Settings(_env_file=None)
    assert settings.env == "development"
    assert settings.log_level == "INFO"
    assert settings.port == 8000
    assert settings.secret_key.get_secret_value() == "change-me-in-production"
    assert "change-me-in-production" not in repr(settings.secret_key)


def test_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    """Environment variables with PYLOSAI_ prefix should override defaults."""
    monkeypatch.setenv("PYLOSAI_ENV", "production")
    monkeypatch.setenv("PYLOSAI_LOG_LEVEL", "warning")
    monkeypatch.setenv("PYLOSAI_PORT", "9000")
    monkeypatch.setenv("PYLOSAI_SECRET_KEY", "super-secret-value")
    monkeypatch.setenv("PYLOSAI_REDIS_URL", "rediss://cache.example.com:6380/1")

    settings = Settings(_env_file=None)
    assert settings.env == "production"
    assert settings.log_level == "WARNING"
    assert settings.port == 9000
    assert settings.secret_key.get_secret_value() == "super-secret-value"
    assert settings.redis_url == "rediss://cache.example.com:6380/1"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("PYLOSAI_PORT", "0"),
        ("PYLOSAI_PORT", "70000"),
        ("PYLOSAI_ENV", "invalid-env"),
        ("PYLOSAI_DATABASE_URL", "mysql://localhost/db"),
        ("PYLOSAI_REDIS_URL", "http://localhost:6379"),
    ],
)
def test_settings_rejects_invalid_values(
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: str,
) -> None:
    """Invalid configuration values should fail fast with ValidationError."""
    monkeypatch.setenv(field, value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_create_app_binds_settings() -> None:
    """create_app should attach resolved settings to application state."""
    get_settings.cache_clear()
    custom = Settings(_env_file=None, env="staging", port=8080)
    application = create_app(settings=custom)
    assert application.state.settings is custom
    assert application.debug is False
