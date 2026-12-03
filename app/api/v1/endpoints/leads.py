
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel

from app.services.lead_repository import lead_repository
from app.core.auth_dependencies import get_current_user
from app.models.user import User


router = APIRouter(
    dependencies=[Depends(get_current_user)]
)


class LeadStatusUpdate(BaseModel):
    status: str


@router.get("/")
def get_all_leads():
    leads = lead_repository.get_all_leads()

    return {
        "total": len(leads),
        "leads": leads
    }


@router.get("/{customer_id}")
def get_lead(customer_id: str):
    lead = lead_repository.get_lead(customer_id)

    if lead is None:
        raise HTTPException(
            status_code=404,
            detail="Customer lead not found"
        )

    return lead


@router.get("/status/{status}")
def get_leads_by_status(status: str):
    try:
        leads = lead_repository.get_leads_by_status(status)

        return {
            "status": status.upper(),
            "total": len(leads),
            "leads": leads
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@router.patch("/{customer_id}/status")
def update_lead_status(
    customer_id: str,
    payload: LeadStatusUpdate
):
    try:
        lead = lead_repository.update_lead_status(
            customer_id,
            payload.status
        )

        if lead is None:
            raise HTTPException(
                status_code=404,
                detail="Customer lead not found"
            )

        return {
            "message": "Lead status updated successfully",
            "lead": lead
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )
