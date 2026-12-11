"""FastAPI application entrypoint for PylosAI Gateway."""

from fastapi import FastAPI

from pylosai import __version__
from pylosai.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    application = FastAPI(
        title="PylosAI Gateway",
        version=__version__,
        debug=resolved_settings.env == "development",
    )
    application.state.settings = resolved_settings
    return application


app = create_app()
