
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, or_
from sqlalchemy.orm import Session

from app.models.preference_memory import PreferenceMemory


class PreferenceMemoryRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        preference: PreferenceMemory
    ) -> PreferenceMemory:
        self.db.add(preference)
        self.db.flush()
        self.db.refresh(preference)

        return preference

    def get_by_id(
        self,
        preference_id: UUID
    ) -> PreferenceMemory | None:
        statement = select(PreferenceMemory).where(
            PreferenceMemory.id == preference_id
        )

        return self.db.execute(statement).scalar_one_or_none()

    def get_by_user_id(
        self,
        user_id: UUID
    ) -> list[PreferenceMemory]:
        statement = (
            select(PreferenceMemory)
            .where(PreferenceMemory.user_id == user_id)
            .order_by(PreferenceMemory.created_at.desc())
        )

        return list(self.db.execute(statement).scalars().all())

    def get_active_preferences(
        self,
        user_id: UUID,
        scope: str | None = None,
        as_of: datetime | None = None
    ) -> list[PreferenceMemory]:

        current_time = as_of or datetime.now(timezone.utc)

        conditions = [
            PreferenceMemory.user_id == user_id,
            PreferenceMemory.status == "active",
            PreferenceMemory.valid_from <= current_time,
            or_(
                PreferenceMemory.valid_until.is_(None),
                PreferenceMemory.valid_until >= current_time
            )
        ]

        if scope is not None:
            conditions.append(PreferenceMemory.scope == scope)

        statement = (
            select(PreferenceMemory)
            .where(*conditions)
            .order_by(PreferenceMemory.created_at.desc())
        )

        return list(self.db.execute(statement).scalars().all())

    def get_active_by_key(
        self,
        user_id: UUID,
        preference_key: str,
        scope: str | None = None,
        as_of: datetime | None = None
    ) -> list[PreferenceMemory]:

        current_time = as_of or datetime.now(timezone.utc)

        conditions = [
            PreferenceMemory.user_id == user_id,
            PreferenceMemory.preference_key == preference_key,
            PreferenceMemory.status == "active",
            PreferenceMemory.valid_from <= current_time,
            or_(
                PreferenceMemory.valid_until.is_(None),
                PreferenceMemory.valid_until >= current_time
            )
        ]

        if scope is not None:
            conditions.append(PreferenceMemory.scope == scope)

        statement = (
            select(PreferenceMemory)
            .where(*conditions)
            .order_by(PreferenceMemory.created_at.desc())
        )

        return list(self.db.execute(statement).scalars().all())

    def update(
        self,
        preference: PreferenceMemory
    ) -> PreferenceMemory:
        self.db.flush()
        self.db.refresh(preference)

        return preference

    def delete(
        self,
        preference: PreferenceMemory
    ) -> None:
        self.db.delete(preference)
