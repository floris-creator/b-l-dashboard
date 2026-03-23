"""FastAPI entrypoint for the Event Outreach Intelligence Platform."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize application resources on startup."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger(__name__)
    logger.info("starting_application", extra={"environment": settings.app_env})
    init_db()
    yield
    logger.info("stopping_application")


settings = get_settings()
app = FastAPI(title=settings.app_name, debug=settings.app_debug, lifespan=lifespan)
app.include_router(api_router)
