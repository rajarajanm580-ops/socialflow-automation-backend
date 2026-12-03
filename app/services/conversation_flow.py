
from typing import Any

from sqlmodel import Session

from app.database.connection import engine
from app.models.conversation_state import (
    ConversationState,
    utc_now
)


class ConversationFlow:

    def _get_engine(self):
        if engine is None:
            raise RuntimeError("DATABASE_URL is not configured.")

        return engine

    # --------------------------------------------------
    # GET CURRENT CONVERSATION STATE
    # --------------------------------------------------

    def get_state(self, customer_id: str) -> str | None:

        with Session(self._get_engine()) as session:
            conversation = session.get(
                ConversationState,
                customer_id
            )

            if conversation is None:
                return None

            return conversation.state

    # --------------------------------------------------
    # SET CONVERSATION STATE
    # --------------------------------------------------

    def set_state(
        self,
        customer_id: str,
        state: str
    ) -> None:

        with Session(self._get_engine()) as session:

            conversation = session.get(
                ConversationState,
                customer_id
            )

            if conversation is None:
                conversation = ConversationState(
                    customer_id=customer_id,
                    state=state,
                    context={}
                )
            else:
                conversation.state = state
                conversation.updated_at = utc_now()

            session.add(conversation)
            session.commit()

    # --------------------------------------------------
    # GET SAVED CONVERSATION CONTEXT
    # --------------------------------------------------

    def get_context(self, customer_id: str) -> dict:

        with Session(self._get_engine()) as session:

            conversation = session.get(
                ConversationState,
                customer_id
            )

            if conversation is None:
                return {}

            return dict(conversation.context or {})

    # --------------------------------------------------
    # REPLACE COMPLETE CONVERSATION CONTEXT
    # --------------------------------------------------

    def set_context(
        self,
        customer_id: str,
        context: dict[str, Any],
        state: str | None = None
    ) -> None:

        with Session(self._get_engine()) as session:

            conversation = session.get(
                ConversationState,
                customer_id
            )

            if conversation is None:
                conversation = ConversationState(
                    customer_id=customer_id,
                    state=state or "collecting_requirements",
                    context=context
                )
            else:
                conversation.context = context
                if state is not None:
                    conversation.state = state

                conversation.updated_at = utc_now()

            session.add(conversation)
            session.commit()

    # --------------------------------------------------
    # UPDATE CONTEXT WITHOUT LOSING EXISTING ANSWERS
    # --------------------------------------------------

    def update_context(
        self,
        customer_id: str,
        updates: dict[str, Any],
        state: str | None = None
    ) -> dict:

        with Session(self._get_engine()) as session:

            conversation = session.get(
                ConversationState,
                customer_id
            )

            if conversation is None:
                conversation = ConversationState(
                    customer_id=customer_id,
                    state=state or "collecting_requirements",
                    context={}
                )

            current_context = dict(
                conversation.context or {}
            )

            current_context.update(updates)

            conversation.context = current_context

            if state is not None:
                conversation.state = state

            conversation.updated_at = utc_now()

            session.add(conversation)
            session.commit()

            return current_context

    # --------------------------------------------------
    # CLEAR CONVERSATION
    # --------------------------------------------------

    def clear_state(self, customer_id: str) -> None:

        with Session(self._get_engine()) as session:

            conversation = session.get(
                ConversationState,
                customer_id
            )

            if conversation is not None:
                session.delete(conversation)
                session.commit()


conversation_flow = ConversationFlow()
