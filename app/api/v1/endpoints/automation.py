from fastapi import APIRouter, HTTPException

from app.schemas.automation import (
    AutomationCreate,
    AutomationResponse
)

from app.models.automation import Automation
from app.database.connection import get_session, engine

from sqlmodel import Session, select

router = APIRouter()


@router.post("/", response_model=AutomationResponse)
def create_automation(data: AutomationCreate):

    if engine is None:
        raise HTTPException(
            status_code=503,
            detail="Database is not configured yet"
        )

    automation = Automation(
        name=data.name,
        keyword=data.keyword,
        reply_message=data.reply_message
    )

    with Session(engine) as session:
        session.add(automation)
        session.commit()
        session.refresh(automation)

        return automation


@router.get("/", response_model=list[AutomationResponse])
def list_automations():

    if engine is None:
        raise HTTPException(
            status_code=503,
            detail="Database is not configured yet"
        )

    with Session(engine) as session:
        statement = select(Automation)

        return session.exec(statement).all()