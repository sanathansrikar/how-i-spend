import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_session
from app.models import Category, User
from app.schemas.expense import ExpenseBulkCreate, ExpenseCreate, ExpenseRead, ExpenseUpdate
from app.services import categories as category_service
from app.services import expenses as expense_service
from app.services import parse_attempts as attempt_service

router = APIRouter(prefix="/expenses", tags=["expenses"])

# Constrained alias: each category name in the query must be 1-50 characters.
CategoryName = Annotated[str, StringConstraints(min_length=1, max_length=50)]


async def _resolve_category(session: AsyncSession, user: User, name: str | None) -> Category | None:
    # Names in, objects out: None means uncategorised; a name that is not the user's is a 422.
    if name is None:
        return None
    category = await category_service.find_category(session, user.id, name)
    if category is None:
        raise HTTPException(status_code=422, detail=f"Unknown categories: {name}.")
    return category


@router.get("", response_model=list[ExpenseRead])
async def list_expenses(
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
    # Repeat the parameter to filter by several: ?category=Food&category=Bills (at most 20).
    # A plain list that defaults to empty, not `list | None`: Swagger UI cannot render an
    # "add item" control for an array-or-null type. It sits before the `= None` parameters
    # because Python requires parameters without a `=` default to come first.
    category: Annotated[list[CategoryName], Query(max_length=20, default_factory=list)],
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ExpenseRead]:
    """The current user's expenses, newest first.

    Dates are inclusive. `category` takes names and may be repeated; an expense matches if it is
    in any of them. A name that is not one of your categories returns 422.
    """
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from must not be after date_to.")
    # Reject typos: a name that is not one of the user's categories is a client mistake, and
    # silently returning an empty list would hide it.
    unknown = await category_service.find_unknown_names(session, user.id, category)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown categories: {', '.join(unknown)}.")
    rows = await expense_service.list_expenses(
        session,
        user.id,
        date_from=date_from,
        date_to=date_to,
        categories=category,
        limit=limit,
        offset=offset,
    )
    return [ExpenseRead.model_validate(row) for row in rows]


@router.post("", response_model=ExpenseRead, status_code=status.HTTP_201_CREATED)
async def create_expense(
    payload: ExpenseCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> ExpenseRead:
    """Create an expense for the current user.

    `category` is a name; one that is not yours returns 422. `currency` defaults to yours.
    """
    category = await _resolve_category(session, user, payload.category)
    expense = await expense_service.create_expense(
        session,
        user,
        amount=payload.amount,
        spent_on=payload.spent_on,
        category=category,
        currency=payload.currency,
        merchant=payload.merchant,
        note=payload.note,
    )
    return ExpenseRead.model_validate(expense)


@router.post("/bulk", response_model=list[ExpenseRead], status_code=status.HTTP_201_CREATED)
async def create_expenses(
    payload: ExpenseBulkCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> list[ExpenseRead]:
    """Create up to 50 expenses at once; all are saved or none are.

    Any unknown category returns 422 naming the offending rows (1-based), and nothing is saved.
    `parse_attempt_id`, if given, must be one of your own parse attempts.
    """
    if payload.parse_attempt_id is not None and not await attempt_service.get_attempt(
        session, user.id, payload.parse_attempt_id
    ):
        raise HTTPException(status_code=422, detail="Unknown parse attempt.")
    # Validate everything up front so a bad row 7 fails the request before any write.
    known = {c.name.lower(): c for c in await category_service.list_categories(session, user.id)}
    bad_rows = [
        f"row {i} ({item.category})"
        for i, item in enumerate(payload.expenses, start=1)
        if item.category and item.category.lower() not in known
    ]
    if bad_rows:
        raise HTTPException(status_code=422, detail=f"Unknown categories: {', '.join(bad_rows)}.")
    rows = [
        {
            "amount": item.amount,
            "spent_on": item.spent_on,
            "category": known[item.category.lower()] if item.category else None,
            "currency": item.currency,
            "merchant": item.merchant,
            "note": item.note,
            "parse_attempt_id": payload.parse_attempt_id,
        }
        for item in payload.expenses
    ]
    created = await expense_service.create_expenses(session, user, rows)
    return [ExpenseRead.model_validate(expense) for expense in created]


@router.get("/{expense_id}", response_model=ExpenseRead)
async def get_expense(
    expense_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> ExpenseRead:
    """One of the current user's expenses; 404 if it does not exist or is not theirs."""
    expense = await expense_service.get_expense(session, user.id, expense_id)
    if expense is None:
        raise HTTPException(status_code=404, detail="Expense not found.")
    return ExpenseRead.model_validate(expense)


@router.patch("/{expense_id}", response_model=ExpenseRead)
async def update_expense(
    expense_id: uuid.UUID,
    payload: ExpenseUpdate,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> ExpenseRead:
    """Change some fields of one of your expenses; fields you leave out stay as they are.

    Send `null` for `category`, `merchant` or `note` to clear them. 404 if it is not yours.
    """
    expense = await expense_service.get_expense(session, user.id, expense_id)
    if expense is None:
        raise HTTPException(status_code=404, detail="Expense not found.")
    # exclude_unset: only what the client actually sent, so omitted fields are not overwritten.
    fields = payload.model_dump(exclude_unset=True)
    if "category" in fields:
        fields["category"] = await _resolve_category(session, user, fields["category"])
    expense = await expense_service.update_expense(session, expense, fields)
    return ExpenseRead.model_validate(expense)


@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_expense(
    expense_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
) -> None:
    """Delete one of your expenses; 404 if it does not exist or is not yours."""
    expense = await expense_service.get_expense(session, user.id, expense_id)
    if expense is None:
        raise HTTPException(status_code=404, detail="Expense not found.")
    await expense_service.delete_expense(session, expense)
