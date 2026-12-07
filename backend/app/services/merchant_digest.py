import uuid
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, Expense


async def merchant_digest(
    session: AsyncSession, user_id: uuid.UUID, limit: int = 30
) -> dict[str, str | None]:
    """The user's most-used merchants, each with the category they usually put it in.

    A compact summary instead of raw expenses: cheap to send, leaks little, and it teaches the
    parser the user's own habits (e.g. Swiggy -> Food).
    """
    rows = await session.execute(
        select(Expense.merchant, Category.name, func.count().label("n"))
        .outerjoin(Category, Expense.category_id == Category.id)
        .where(Expense.user_id == user_id, Expense.merchant.is_not(None))
        .group_by(Expense.merchant, Category.name)
    )
    totals: dict[str, int] = defaultdict(int)
    best: dict[str, tuple[int, str | None]] = {}
    for merchant, category, n in rows:
        assert merchant is not None
        totals[merchant] += n
        # Mode per merchant: the category used most often wins.
        if merchant not in best or n > best[merchant][0]:
            best[merchant] = (n, category)
    top = sorted(totals, key=lambda m: (-totals[m], m))[:limit]
    return {merchant: best[merchant][1] for merchant in top}
