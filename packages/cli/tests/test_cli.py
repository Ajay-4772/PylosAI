"""Tests for the PylosAI Typer CLI."""

from pathlib import Path

from typer.testing import CliRunner

from pylosai_cli.main import app

runner = CliRunner()


def test_cli_help_lists_all_commands() -> None:
    """Top-level `pylosai --help` should expose all expected subcommands."""
    res = runner.invoke(app, ["--help"])
    assert res.exit_code == 0
    for cmd in ("init", "start", "status", "keys", "providers", "models", "usage", "logs", "bench"):
        assert cmd in res.output


def test_cli_init_creates_env_file(tmp_path: Path) -> None:
    """`pylosai init` should create a starter .env file without overwriting existing ones."""
    target = tmp_path / ".env"
    res = runner.invoke(app, ["init", "--env-file", str(target)])
    assert res.exit_code == 0
    assert target.exists()
    assert "PYLOSAI_PORT=8000" in target.read_text(encoding="utf-8")

    res2 = runner.invoke(app, ["init", "--env-file", str(target)])
    assert res2.exit_code == 0
    assert "already exists" in res2.output
