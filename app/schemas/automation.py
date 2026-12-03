from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class AutomationCreate(BaseModel):

    name: str = Field(min_length=2, max_length=100)

    keyword: str = Field(min_length=1, max_length=100)

    reply_message: str = Field(
        min_length=1,
        max_length=1000
    )


class AutomationResponse(BaseModel):

    id: int

    name: str

    keyword: str

    reply_message: str

    is_active: bool

    created_at: datetime


class AutomationUpdate(BaseModel):

    name: Optional[str] = None

    keyword: Optional[str] = None

    reply_message: Optional[str] = None

    is_active: Optional[bool] = None