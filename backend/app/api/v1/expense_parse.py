from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_expense_parser
from app.core.config import get_settings
from app.db.session import get_session
from app.models import User
from app.schemas.parse import DraftRead, ParseRequest, ParseResponse
from app.services import expense_parsing
from app.services.expense_parser import ExpenseParser, ParserError

# Separate router file (single responsibility): AI parsing is its own concern, not CRUD.
router = APIRouter(prefix="/expenses", tags=["expenses"])


@router.post("/parse", response_model=ParseResponse)
async def parse_expenses(
    payload: ParseRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    user: Annotated[User, Depends(get_current_user)],
    parser: Annotated[ExpenseParser, Depends(get_expense_parser)],
) -> ParseResponse:
    """Turn typed or dictated text into draft expenses. Nothing is saved.

    Review the drafts, then send them to `POST /expenses/bulk` with the returned `attempt_id`.
    A low-confidence or empty parse comes back `rejected` with no drafts and a reason.
    """
    try:
        attempt, drafts = await expense_parsing.parse_expenses(
            session,
            user,
            parser,
            text=payload.text,
            input_mode=payload.input_mode,
            today=payload.today or date.today(),
            min_confidence=get_settings().parse_min_confidence,
        )
    except ParserError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ParseResponse(
        attempt_id=attempt.id,
        status="accepted" if attempt.status == "accepted" else "rejected",
        confidence=float(attempt.confidence),
        reasoning=attempt.reasoning,
        drafts=[DraftRead.model_validate(d, from_attributes=True) for d in drafts],
    )
