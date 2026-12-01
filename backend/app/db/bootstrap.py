"""Create the real (non-demo) account with starter categories: `python -m app.db.bootstrap`."""

import asyncio
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import SessionFactory, engine
from app.models import Category, User

CATEGORY_NAMES = ["Food", "Transport", "Entertainment", "Bills", "Shopping", "Health", "Other"]


async def bootstrap(session: AsyncSession) -> bool:
    # Idempotent: runs on every deploy, so an existing account (and its data) is never touched.
    email = get_settings().demo_user_email
    if await session.scalar(select(User.id).where(User.email == email)):
        return False
    user = User(full_name="Me", email=email, currency="INR", monthly_income=Decimal("0"))
    session.add(user)
    await session.flush()
    session.add_all(Category(user_id=user.id, name=name) for name in CATEGORY_NAMES)
    await session.commit()
    return True


async def main() -> None:
    async with SessionFactory() as session:
        created = await bootstrap(session)
    await engine.dispose()
    print("Created account." if created else "Account exists; skipped.")


if __name__ == "__main__":
    asyncio.run(main())
