from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.auth import BasicAuthMiddleware
from app.core.config import get_settings
from app.core.spa import SPAStaticFiles


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix="/api/v1")
    # Mounted last: the catch-all frontend must not shadow the API routes above.
    if Path(settings.static_dir).is_dir():
        app.mount("/", SPAStaticFiles(directory=settings.static_dir, html=True), name="frontend")
    if settings.app_password:
        # Added last = outermost, so the gate runs before everything else.
        app.add_middleware(BasicAuthMiddleware, password=settings.app_password)
    return app


app = create_app()
