import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Bounded input: caps both abuse and the tokens spent per call on the free tier.
    text: str = Field(min_length=1, max_length=2000)
    # Voice is transcribed in the browser, so the server only ever sees text; the mode is
    # recorded so voice and typed accuracy can be compared later.
    input_mode: Literal["text", "voice"] = "text"
    # The client's own calendar day: "yesterday" depends on the user's timezone, not the server's.
    today: date | None = None


class DraftRead(BaseModel):
    amount: Decimal
    spent_on: date
    category: str | None
    merchant: str | None
    note: str | None


class ParseResponse(BaseModel):
    attempt_id: uuid.UUID
    status: Literal["accepted", "rejected"]
    confidence: float
    reasoning: str
    # Drafts only: nothing is saved until the client posts them to /expenses/bulk.
    drafts: list[DraftRead]
