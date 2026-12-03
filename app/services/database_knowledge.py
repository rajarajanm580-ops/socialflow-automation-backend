
from sqlalchemy import text
from sqlmodel import Session, select

from app.database.connection import engine
from app.models.automation import Automation


class DatabaseKnowledge:

    def _get_session(self):
        if engine is None:
            raise RuntimeError("DATABASE_URL is not configured.")

        return Session(engine)

    # --------------------------------------------------
    # AUTOMATIONS
    # --------------------------------------------------

    def get_active_automations(self) -> list[dict]:

        with self._get_session() as session:
            statement = (
                select(Automation)
                .where(Automation.is_active.is_(True))
                .order_by(Automation.id)
            )

            automations = session.exec(statement).all()

            return [
                {
                    "id": item.id,
                    "name": item.name,
                    "keyword": item.keyword,
                    "reply_message": item.reply_message
                }
                for item in automations
            ]

    def search_relevant_automations(
        self,
        customer_message: str
    ) -> list[dict]:

        if not customer_message or not customer_message.strip():
            return []

        automations = self.get_active_automations()
        message = customer_message.casefold()

        return [
            automation
            for automation in automations
            if automation["keyword"]
            and automation["keyword"].strip().casefold() in message
        ]

    # --------------------------------------------------
    # APPROVED BUSINESS SERVICES
    # --------------------------------------------------

    def get_approved_services(self) -> list[dict]:

        query = text("""
            SELECT
                id,
                division_id,
                code,
                name,
                short_description,
                full_description,
                customer_requirements,
                deliverables,
                process_steps
            FROM public.businessservice
            WHERE is_active = TRUE
              AND approval_status = 'APPROVED'
            ORDER BY id
        """)

        with self._get_session() as session:
            result = session.execute(query)
            return [
                dict(row)
                for row in result.mappings().all()
            ]

    # --------------------------------------------------
    # SERVICE QUESTIONS FOR GUIDED CONVERSATIONS
    # --------------------------------------------------

    def get_service_questions(self) -> list[dict]:

        query = text("""
            SELECT
                q.id,
                q.service_id,
                s.code AS service_code,
                s.name AS service_name,
                q.question_key,
                q.question_text,
                q.answer_type,
                q.options,
                q.answer_field,
                q.allow_other,
                q.allow_skip,
                q.display_order,
                q.is_required
            FROM public.servicequestion q
            INNER JOIN public.businessservice s
                ON s.id = q.service_id
            WHERE q.is_active = TRUE
              AND s.is_active = TRUE
              AND s.approval_status = 'APPROVED'
            ORDER BY
                q.service_id,
                q.display_order,
                q.id
        """)

        with self._get_session() as session:
            result = session.execute(query)

            return [
                dict(row)
                for row in result.mappings().all()
            ]

    # --------------------------------------------------
    # QUESTIONS FOR ONE SELECTED SERVICE
    # --------------------------------------------------

    def get_questions_for_service(
        self,
        service_id: int
    ) -> list[dict]:

        query = text("""
            SELECT
                q.id,
                q.service_id,
                s.code AS service_code,
                s.name AS service_name,
                q.question_key,
                q.question_text,
                q.answer_type,
                q.options,
                q.answer_field,
                q.allow_other,
                q.allow_skip,
                q.display_order,
                q.is_required
            FROM public.servicequestion q
            INNER JOIN public.businessservice s
                ON s.id = q.service_id
            WHERE q.service_id = :service_id
              AND q.is_active = TRUE
              AND s.is_active = TRUE
              AND s.approval_status = 'APPROVED'
            ORDER BY
                q.display_order,
                q.id
        """)

        with self._get_session() as session:
            result = session.execute(
                query,
                {"service_id": service_id}
            )

            return [
                dict(row)
                for row in result.mappings().all()
            ]

    # --------------------------------------------------
    # APPROVED FAQs
    # --------------------------------------------------

    def get_approved_faqs(self) -> list[dict]:

        query = text("""
            SELECT
                id,
                service_id,
                question,
                answer
            FROM public.businessfaq
            WHERE approval_status = 'APPROVED'
            ORDER BY id
        """)

        with self._get_session() as session:
            result = session.execute(query)

            return [
                dict(row)
                for row in result.mappings().all()
            ]

    # --------------------------------------------------
    # APPROVED SERVICE PACKAGES AND PRICES
    # --------------------------------------------------

    def get_approved_packages(self) -> list[dict]:

        query = text("""
            SELECT
                id,
                service_id,
                name,
                description,
                features,
                CAST(price_amount AS FLOAT) AS price_amount,
                currency,
                price_type,
                delivery_timeline
            FROM public.servicepackage
            WHERE is_active = TRUE
              AND pricing_status = 'APPROVED'
            ORDER BY service_id, id
        """)

        with self._get_session() as session:
            result = session.execute(query)

            return [
                dict(row)
                for row in result.mappings().all()
            ]

    # --------------------------------------------------
    # COMPLETE APPROVED BUSINESS KNOWLEDGE
    # --------------------------------------------------

    def get_knowledge(self) -> dict:

        return {
            "active_automations": self.get_active_automations(),
            "approved_services": self.get_approved_services(),
            "approved_faqs": self.get_approved_faqs(),
            "approved_packages": self.get_approved_packages(),
            "service_questions": self.get_service_questions()
        }


database_knowledge = DatabaseKnowledge()
