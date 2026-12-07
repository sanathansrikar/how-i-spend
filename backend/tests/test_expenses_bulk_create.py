from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Category, Expense, User
from tests.factories import make_attempt, make_user

URL = "/api/v1/expenses/bulk"


@pytest.fixture
async def demo_user(session: AsyncSession) -> User:
    return await make_user(session, email=get_settings().demo_user_email)


async def _count(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(Expense)) or 0


async def test_creates_every_expense_and_returns_them_in_order(
    client: AsyncClient, session: AsyncSession, demo_user: User
) -> None:
    session.add(Category(user_id=demo_user.id, name="Food"))
    await session.flush()

    response = await client.post(
        URL,
        json={
            "expenses": [
                {"amount": "450", "spent_on": "2026-12-04", "merchant": "Garage"},
                {"amount": "180", "spent_on": "2026-12-04", "category": "food", "currency": "inr"},
            ]
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert [row["amount"] for row in body] == ["450.00", "180.00"]
    assert body[0]["category"] is None
    assert body[1]["category"] == "Food"
    assert body[1]["currency"] == "INR"
    assert await _count(session) == 2


async def test_unknown_category_saves_nothing_and_names_the_row(
    client: AsyncClient, session: AsyncSession, demo_user: User
) -> None:
    response = await client.post(
        URL,
        json={
            "expenses": [
                {"amount": "1", "spent_on": "2026-12-04"},
                {"amount": "2", "spent_on": "2026-12-04", "category": "Nope"},
            ]
        },
    )

    assert response.status_code == 422
    assert "row 2 (Nope)" in response.json()["detail"]
    assert await _count(session) == 0


async def test_invalid_row_rejects_the_whole_batch(
    client: AsyncClient, session: AsyncSession, demo_user: User
) -> None:
    response = await client.post(
        URL,
        json={
            "expenses": [
                {"amount": "1", "spent_on": "2026-12-04"},
                {"amount": "-5", "spent_on": "2026-12-04"},
            ]
        },
    )

    assert response.status_code == 422
    assert await _count(session) == 0


@pytest.mark.parametrize("count", [0, 51])
async def test_batch_size_is_bounded(client: AsyncClient, demo_user: User, count: int) -> None:
    rows = [{"amount": "1", "spent_on": "2026-12-04"}] * count
    assert (await client.post(URL, json={"expenses": rows})).status_code == 422


async def test_links_expenses_to_the_parse_attempt(
    client: AsyncClient, session: AsyncSession, demo_user: User
) -> None:
    attempt = make_attempt(demo_user)
    session.add(attempt)
    await session.flush()

    response = await client.post(
        URL,
        json={
            "parse_attempt_id": str(attempt.id),
            "expenses": [{"amount": "9.5", "spent_on": "2026-12-04"}],
        },
    )

    assert response.status_code == 201
    linked = await session.scalar(select(Expense.parse_attempt_id))
    assert linked == attempt.id
    assert await session.scalar(select(Expense.amount)) == Decimal("9.50")


async def test_rejects_another_users_parse_attempt(
    client: AsyncClient, session: AsyncSession, demo_user: User
) -> None:
    other = await make_user(session, email="other@example.com")
    attempt = make_attempt(other)
    session.add(attempt)
    await session.flush()

    response = await client.post(
        URL,
        json={
            "parse_attempt_id": str(attempt.id),
            "expenses": [{"amount": "1", "spent_on": "2026-12-04"}],
        },
    )

    assert response.status_code == 422
    assert await _count(session) == 0
