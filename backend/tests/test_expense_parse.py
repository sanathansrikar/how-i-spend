from collections.abc import Iterator, Mapping, Sequence
from datetime import date
from decimal import Decimal

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_expense_parser
from app.core.config import get_settings
from app.main import app
from app.models import Category, ExpenseParseAttempt, User
from app.services.expense_parser import (
    DraftExpense,
    GeminiExpenseParser,
    ParserError,
    ParseResult,
)
from tests.factories import make_expense, make_user

URL = "/api/v1/expenses/parse"


class FakeParser:
    """Stands in for the AI: returns a canned answer and remembers what it was asked."""

    def __init__(self, result: ParseResult | None = None, error: str | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[dict[str, object]] = []

    async def parse(
        self,
        text: str,
        *,
        today: date,
        categories: Sequence[str],
        merchants: Mapping[str, str | None],
        currency: str,
    ) -> ParseResult:
        self.calls.append(
            {"text": text, "today": today, "categories": list(categories), "merchants": merchants}
        )
        if self.error:
            raise ParserError(self.error)
        assert self.result is not None
        return self.result


def _result(confidence: float = 0.9, category: str | None = "food") -> ParseResult:
    return ParseResult(
        drafts=[
            DraftExpense(
                amount=Decimal("450"), spent_on=date(2026, 12, 4), merchant="Garage", note="tyre"
            ),
            DraftExpense(amount=Decimal("180"), spent_on=date(2026, 12, 4), category=category),
        ],
        confidence=confidence,
        reasoning="Two amounts found.",
        model="fake-model",
        raw={"expenses": []},
    )


@pytest.fixture
async def demo_user(session: AsyncSession) -> User:
    return await make_user(session, email=get_settings().demo_user_email)


@pytest.fixture
def use_parser() -> Iterator[None]:
    yield
    app.dependency_overrides.pop(get_expense_parser, None)


def _install(parser: FakeParser) -> None:
    app.dependency_overrides[get_expense_parser] = lambda: parser


async def test_returns_drafts_with_categories_snapped_to_the_users_spelling(
    client: AsyncClient, session: AsyncSession, demo_user: User, use_parser: None
) -> None:
    session.add(Category(user_id=demo_user.id, name="Food"))
    await session.flush()
    _install(FakeParser(_result()))

    response = await client.post(URL, json={"text": "tyre 450, lunch 180", "today": "2026-12-04"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "accepted"
    assert [d["amount"] for d in body["drafts"]] == ["450.00", "180.00"]
    assert body["drafts"][1]["category"] == "Food"


async def test_unknown_category_becomes_uncategorised(
    client: AsyncClient, demo_user: User, use_parser: None
) -> None:
    _install(FakeParser(_result(category="Spaceships")))

    body = (await client.post(URL, json={"text": "x 1"})).json()

    assert body["drafts"][1]["category"] is None


async def test_low_confidence_is_rejected_with_no_drafts(
    client: AsyncClient, session: AsyncSession, demo_user: User, use_parser: None
) -> None:
    _install(FakeParser(_result(confidence=0.2)))

    body = (await client.post(URL, json={"text": "maybe 5?"})).json()

    assert body["status"] == "rejected"
    assert body["drafts"] == []
    attempt = await session.scalar(select(ExpenseParseAttempt))
    assert attempt is not None
    assert attempt.status == "rejected"
    assert attempt.raw_input == "maybe 5?"


async def test_records_the_attempt_for_later_review(
    client: AsyncClient, session: AsyncSession, demo_user: User, use_parser: None
) -> None:
    _install(FakeParser(_result()))

    body = (await client.post(URL, json={"text": "hi", "input_mode": "voice"})).json()

    attempt = await session.scalar(select(ExpenseParseAttempt))
    assert attempt is not None
    assert str(attempt.id) == body["attempt_id"]
    assert attempt.input_mode == "voice"
    assert attempt.model == "fake-model"
    assert attempt.status == "accepted"


async def test_parser_failure_is_a_502_and_still_recorded(
    client: AsyncClient, session: AsyncSession, demo_user: User, use_parser: None
) -> None:
    _install(FakeParser(error="AI service returned 429"))

    response = await client.post(URL, json={"text": "coffee 5"})

    assert response.status_code == 502
    attempt = await session.scalar(select(ExpenseParseAttempt))
    assert attempt is not None
    assert attempt.status == "rejected"
    assert "429" in attempt.reasoning


async def test_parser_gets_the_users_categories_merchants_and_day(
    client: AsyncClient, session: AsyncSession, demo_user: User, use_parser: None
) -> None:
    food = Category(user_id=demo_user.id, name="Food")
    session.add(food)
    await session.flush()
    for _ in range(2):
        session.add(make_expense(demo_user, merchant="Swiggy", category_id=food.id))
    session.add(make_expense(demo_user, merchant="Uber"))
    await session.flush()
    parser = FakeParser(_result())
    _install(parser)

    await client.post(URL, json={"text": "swiggy 300", "today": "2026-12-05"})

    call = parser.calls[0]
    assert call["categories"] == ["Food"]
    assert call["merchants"] == {"Swiggy": "Food", "Uber": None}
    assert call["today"] == date(2026, 12, 5)


async def test_503_when_ai_is_not_configured(
    client: AsyncClient, demo_user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "gemini_api_key", "")

    assert (await client.post(URL, json={"text": "x 1"})).status_code == 503


@pytest.mark.parametrize("text", ["", "x" * 2001])
async def test_text_length_is_bounded(
    client: AsyncClient, demo_user: User, text: str, use_parser: None
) -> None:
    _install(FakeParser(_result()))
    assert (await client.post(URL, json={"text": text})).status_code == 422


# --- the Gemini adapter, with the network replaced by a mock transport ---


def _gemini(handler: httpx.MockTransport) -> GeminiExpenseParser:
    return GeminiExpenseParser("key", "m", httpx.AsyncClient(transport=handler))


async def _ask(parser: GeminiExpenseParser) -> ParseResult:
    return await parser.parse(
        "coffee 120", today=date(2026, 12, 4), categories=["Food"], merchants={}, currency="INR"
    )


def _reply(text: str) -> httpx.Response:
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


async def test_gemini_adapter_reads_structured_output_and_sends_key_in_header() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _reply(
            '{"expenses":[{"amount":120.0,"spent_on":"2026-12-04","category":"Food",'
            '"merchant":null,"note":"coffee"}],"confidence":1.4,"reasoning":"ok"}'
        )

    result = await _ask(_gemini(httpx.MockTransport(handler)))

    assert result.drafts[0].amount == Decimal("120.00")
    assert result.confidence == 1.0
    assert seen[0].headers["x-goog-api-key"] == "key"
    assert "key" not in str(seen[0].url)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(429),
        _reply("not json"),
        _reply(
            '{"expenses":[{"amount":-5,"spent_on":"2026-12-04"}],"confidence":1,"reasoning":"x"}'
        ),
        httpx.Response(200, json={"candidates": []}),
    ],
)
async def test_gemini_adapter_turns_bad_answers_into_parser_errors(
    response: httpx.Response,
) -> None:
    parser = _gemini(httpx.MockTransport(lambda _: response))

    with pytest.raises(ParserError):
        await _ask(parser)
