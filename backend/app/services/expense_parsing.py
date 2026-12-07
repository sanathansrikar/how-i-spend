from datetime import date
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ExpenseParseAttempt, User
from app.services import categories as category_service
from app.services.expense_parser import DraftExpense, ExpenseParser, ParserError
from app.services.merchant_digest import merchant_digest


async def parse_expenses(
    session: AsyncSession,
    user: User,
    parser: ExpenseParser,
    *,
    text: str,
    input_mode: str,
    today: date,
    min_confidence: float,
) -> tuple[ExpenseParseAttempt, list[DraftExpense]]:
    """Run the parser, keep a record of the attempt, and return the usable drafts.

    The attempt is stored even when parsing fails or is rejected: those rows are exactly what we
    need later to find where the parser goes wrong.
    """
    categories = [c.name for c in await category_service.list_categories(session, user.id)]
    merchants = await merchant_digest(session, user.id)
    try:
        result = await parser.parse(
            text,
            today=today,
            categories=categories,
            merchants=merchants,
            currency=user.currency,
        )
    except ParserError as exc:
        attempt = ExpenseParseAttempt(
            user_id=user.id,
            input_mode=input_mode,
            raw_input=text,
            status="rejected",
            confidence=Decimal(0),
            reasoning=f"Parser error: {exc}"[:500],
            model="unavailable",
        )
        session.add(attempt)
        await session.commit()
        raise

    # Guardrail: snap categories to the user's own spelling; anything unknown becomes uncategorised.
    by_lower = {name.lower(): name for name in categories}
    for draft in result.drafts:
        draft.category = by_lower.get(draft.category.lower()) if draft.category else None

    accepted = bool(result.drafts) and result.confidence >= min_confidence
    attempt = ExpenseParseAttempt(
        user_id=user.id,
        input_mode=input_mode,
        raw_input=text,
        status="accepted" if accepted else "rejected",
        confidence=Decimal(str(round(result.confidence, 2))),
        reasoning=result.reasoning,
        model=result.model,
        parsed_payload=result.raw,
    )
    session.add(attempt)
    await session.commit()
    return attempt, result.drafts if accepted else []
