
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.pending_preference_clarification import (
    PendingPreferenceClarification,
)


class PendingPreferenceClarificationRepository:

    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        clarification: PendingPreferenceClarification,
    ):
        self.db.add(clarification)
        self.db.flush()
        self.db.refresh(clarification)

        return clarification

    def get_by_id(
        self,
        clarification_id: UUID,
    ):
        statement = select(
            PendingPreferenceClarification
        ).where(
            PendingPreferenceClarification.id == clarification_id
        )

        return self.db.execute(
            statement
        ).scalar_one_or_none()

    
    def get_latest_pending(
        self,
        user_id: UUID,
        conversation_id: UUID,
    ):
        statement = (
            select(PendingPreferenceClarification)
            .where(
                PendingPreferenceClarification.user_id == user_id,
                PendingPreferenceClarification.conversation_id
                == conversation_id,
                PendingPreferenceClarification.status == "pending",
            )
            .order_by(
                PendingPreferenceClarification.created_at.desc()
            )
            .limit(1)
            .with_for_update()
        )

        return self.db.execute(
            statement
        ).scalar_one_or_none()


    def get_all_by_user(
        self,
        user_id: UUID,
    ):
        statement = (
            select(PendingPreferenceClarification)
            .where(
                PendingPreferenceClarification.user_id == user_id
            )
            .order_by(
                PendingPreferenceClarification.created_at.desc()
            )
        )

        return list(
            self.db.execute(statement).scalars().all()
        )

    def update(
        self,
        clarification: PendingPreferenceClarification,
    ):
        self.db.flush()
        self.db.refresh(clarification)

        return clarification
