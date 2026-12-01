import base64
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.auth import BasicAuthMiddleware
from app.core.config import Settings


def _basic(password: str) -> dict[str, str]:
    return {"Authorization": "Basic " + base64.b64encode(f"me:{password}".encode()).decode()}


@pytest.fixture
async def gated() -> AsyncIterator[AsyncClient]:
    app = FastAPI()

    @app.get("/secret")
    async def secret() -> str:
        return "ok"

    @app.get("/api/v1/health")
    async def health() -> str:
        return "up"

    app.add_middleware(BasicAuthMiddleware, password="pw")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        yield client


async def test_rejects_missing_and_wrong_password(gated: AsyncClient) -> None:
    missing = await gated.get("/secret")
    assert missing.status_code == 401
    assert "Basic" in missing.headers["www-authenticate"]
    assert (await gated.get("/secret", headers=_basic("nope"))).status_code == 401


async def test_accepts_correct_password(gated: AsyncClient) -> None:
    assert (await gated.get("/secret", headers=_basic("pw"))).status_code == 200


async def test_health_is_open(gated: AsyncClient) -> None:
    assert (await gated.get("/api/v1/health")).status_code == 200


def test_database_url_is_adapted_for_asyncpg() -> None:
    url = Settings(database_url="postgresql://u:p@h/db?sslmode=require").database_url
    assert url == "postgresql+asyncpg://u:p@h/db?ssl=require"
