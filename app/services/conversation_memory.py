
from sqlmodel import Session, select

from app.database.connection import engine
from app.models.conversation import ConversationMessage


class ConversationMemory:

    MAX_MESSAGES = 10

    def _get_engine(self):
        if engine is None:
            raise RuntimeError(
                "DATABASE_URL is not configured."
            )

        return engine

    def get_history(
        self,
        customer_id: str
    ) -> list[dict[str, str]]:

        db_engine = self._get_engine()

        with Session(db_engine) as session:

            statement = (
                select(ConversationMessage)
                .where(
                    ConversationMessage.customer_id == customer_id
                )
                .order_by(
                    ConversationMessage.created_at.desc(),
                    ConversationMessage.id.desc()
                )
                .limit(self.MAX_MESSAGES)
            )

            messages = session.exec(statement).all()
            messages.reverse()

            return [
                {
                    "role": message.role,
                    "content": message.content
                }
                for message in messages
            ]

    def add_message(
        self,
        customer_id: str,
        role: str,
        content: str,
        tenant_id: str | None = None,
        instagram_account_id: str | None = None,
    ) -> None:

        if role not in ("user", "assistant"):
            raise ValueError("Invalid conversation role")

        if not customer_id or not content.strip():
            raise ValueError(
                "Customer ID and message content are required."
            )

        db_engine = self._get_engine()

        with Session(db_engine) as session:

            message = ConversationMessage(
                customer_id=customer_id,
                role=role,
                content=content.strip(),
                tenant_id=tenant_id,
                instagram_account_id=instagram_account_id,
            )

            session.add(message)
            session.commit()

            # Keep only the latest 10 messages per customer.
            statement = (
                select(ConversationMessage)
                .where(
                    ConversationMessage.customer_id == customer_id
                )
                .order_by(
                    ConversationMessage.created_at.desc(),
                    ConversationMessage.id.desc()
                )
                .offset(self.MAX_MESSAGES)
            )

            older_messages = session.exec(statement).all()

            for old_message in older_messages:
                session.delete(old_message)

            if older_messages:
                session.commit()

    def clear_history(self, customer_id: str) -> None:

        db_engine = self._get_engine()

        with Session(db_engine) as session:

            statement = select(ConversationMessage).where(
                ConversationMessage.customer_id == customer_id
            )

            messages = session.exec(statement).all()

            for message in messages:
                session.delete(message)

            session.commit()


conversation_memory = ConversationMemory()
