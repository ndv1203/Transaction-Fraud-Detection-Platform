"""FastAPI application factory, CORS setup, and lifecycle management."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.dependencies import dispose_db_manager
from app.api.routes import api_router, health_router
from fraud_detection.utils.logger import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and graceful shutdown of database connection pools.

    Args:
        _app: FastAPI application instance.

    Yields:
        Control back to FastAPI while the server is running.
    """
    logger.info("Starting Transaction Fraud Detection API...")
    yield
    dispose_db_manager()
    logger.info("Shut down Transaction Fraud Detection API and disposed DB pool.")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance.

    Returns:
        Configured `FastAPI` application with `/health` and `/api/v1` routers.
    """
    application = FastAPI(
        title="Transaction Fraud Detection Platform API",
        description=(
            "REST API for real-time Sparkov transaction scoring, alert "
            "investigation workflows, and 3-tier PostgreSQL analytics KPIs."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(ValueError)
    async def value_error_handler(
        _request: Request, exc: ValueError
    ) -> JSONResponse:
        """Convert domain `ValueError` exceptions into structured HTTP 400 errors."""
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": str(exc)},
        )

    application.include_router(health_router)
    application.include_router(api_router)
    return application


app = create_app()
