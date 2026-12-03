
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.database.connection import engine
from app.models.user import User
from app.models.conversation import ConversationMessage
from app.core.auth_security import decode_access_token
from app.services.instagram_connection_service import (
    instagram_connection_service,
)
from app.services.instagram import instagram_service


router = APIRouter()


class ReplyRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


def authenticated_user(authorization: str | None):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated.")

    payload = decode_access_token(authorization[7:].strip())

    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid session.")

    if engine is None:
        raise HTTPException(status_code=503, detail="Database unavailable.")

    with Session(engine) as session:
        user = session.get(User, int(payload["sub"]))

        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="Invalid user.")

        return str(user.id)


def parse_conversation_id(conversation_id: str):
    # Conversation IDs are formatted as InstagramAccountID:CustomerID.
    parts = conversation_id.split(":", 1)

    if len(parts) != 2 or not all(parts):
        raise HTTPException(status_code=400, detail="Invalid conversation ID.")

    return parts[0], parts[1]


def get_owned_connection(tenant_id: str, account_id: str):
    connection = instagram_connection_service.get_connection_by_account(
        account_id
    )

    if (
        not connection
        or not connection.is_active
        or str(connection.tenant_id) != tenant_id
    ):
        raise HTTPException(
            status_code=404,
            detail="Instagram account is not connected to this CRM user.",
        )

    return connection


@router.get("/")
def list_conversations(
    authorization: str | None = Header(default=None),
):
    tenant_id = authenticated_user(authorization)

    if engine is None:
        raise HTTPException(status_code=503, detail="Database unavailable.")

    with Session(engine) as session:
        rows = session.exec(
            select(ConversationMessage)
            .where(ConversationMessage.tenant_id == tenant_id)
            .order_by(ConversationMessage.created_at.desc())
            .limit(1000)
        ).all()

    grouped = {}

    for row in rows:
        account_id = row.instagram_account_id

        if not account_id:
            continue

        key = f"{account_id}:{row.customer_id}"

        if key not in grouped:
            grouped[key] = {
                "customer_id": key,
                "customer_name": row.customer_id,
                "last_message": row.content,
                "updated_at": row.created_at.isoformat(),
                "unread_count": 0,
            }

    return {"conversations": list(grouped.values())}


@router.get("/{conversation_id}")
def get_conversation_messages(
    conversation_id: str,
    authorization: str | None = Header(default=None),
):
    tenant_id = authenticated_user(authorization)
    account_id, customer_id = parse_conversation_id(conversation_id)

    get_owned_connection(tenant_id, account_id)

    if engine is None:
        raise HTTPException(status_code=503, detail="Database unavailable.")

    with Session(engine) as session:
        rows = session.exec(
            select(ConversationMessage)
            .where(
                ConversationMessage.tenant_id == tenant_id,
                ConversationMessage.instagram_account_id == account_id,
                ConversationMessage.customer_id == customer_id,
            )
            .order_by(
                ConversationMessage.created_at.asc(),
                ConversationMessage.id.asc(),
            )
        ).all()

    return {
        "messages": [
            {
                "id": row.id,
                "role": row.role,
                "content": row.content,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.post("/{conversation_id}")
def send_conversation_reply(
    conversation_id: str,
    payload: ReplyRequest,
    authorization: str | None = Header(default=None),
):
    tenant_id = authenticated_user(authorization)
    account_id, customer_id = parse_conversation_id(conversation_id)

    get_owned_connection(tenant_id, account_id)

    access_token = instagram_connection_service.get_access_token(account_id)

    if not access_token:
        raise HTTPException(
            status_code=400,
            detail="Instagram access token is unavailable. Reconnect the account.",
        )

    message_text = payload.message.strip()

    if not message_text:
        raise HTTPException(status_code=400, detail="Reply cannot be empty.")

    try:
        instagram_service.send_direct_message(
            recipient_id=customer_id,
            message=message_text,
            access_token=access_token,
            instagram_account_id=account_id,
        )
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Instagram could not send the reply.",
        )

    from app.services.conversation_memory import conversation_memory

    conversation_memory.add_message(
        customer_id,
        "assistant",
        message_text,
        tenant_id=tenant_id,
        instagram_account_id=account_id,
    )

    return {"success": True, "message": "Instagram reply sent."}
