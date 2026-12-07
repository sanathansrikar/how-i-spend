import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ExpenseParseAttempt


async def get_attempt(
    session: AsyncSession, user_id: uuid.UUID, attempt_id: uuid.UUID
) -> ExpenseParseAttempt | None:
    # Tenant scoping: someone else's attempt looks the same as a missing one.
    return await session.scalar(
        select(ExpenseParseAttempt).where(
            ExpenseParseAttempt.id == attempt_id, ExpenseParseAttempt.user_id == user_id
        )
    )
