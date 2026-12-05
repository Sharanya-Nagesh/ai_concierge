
from datetime import datetime, timezone, timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.pending_preference_clarification import (
    PendingPreferenceClarification,
)
from app.repositories.pending_preference_clarification_repository import (
    PendingPreferenceClarificationRepository,
)
from app.services.preference_memory_service import (
    PreferenceMemoryService,
)


class PendingPreferenceClarificationService:

    def __init__(self, db: Session):
        self.db = db

        self.repository = (
            PendingPreferenceClarificationRepository(db)
        )

        self.memory_service = PreferenceMemoryService(db)

    def create_pending_clarification(
        self,
        user_id: UUID,
        conversation_id: UUID,
        preference_key: str,
        proposed_value: str,
        clarification_question: str,
        scope: str = "global",
        previous_preference_id: UUID | None = None,
        source_message_id: UUID | None = None,
        expiration_hours: int = 24,
    ) -> PendingPreferenceClarification:

        if expiration_hours <= 0:
            raise ValueError(
                "expiration_hours must be greater than zero"
            )

        now = datetime.now(timezone.utc)

        clarification = PendingPreferenceClarification(
            user_id=user_id,
            conversation_id=conversation_id,
            preference_key=preference_key,
            proposed_value=proposed_value,
            scope=scope,
            previous_preference_id=previous_preference_id,
            source_message_id=source_message_id,
            clarification_question=clarification_question,
            status="pending",
            created_at=now,
            expires_at=now + timedelta(hours=expiration_hours),
        )

        return self.repository.create(clarification)

    def get_latest_pending(
        self,
        user_id: UUID,
        conversation_id: UUID,
    ):

        clarification = self.repository.get_latest_pending(
            user_id=user_id,
            conversation_id=conversation_id,
        )

        if clarification is None:
            return None

        return clarification

    def _get_active_permanent_preference(
        self,
        user_id: UUID,
        preference_key: str,
        scope: str,
    ):

        preferences = self.memory_service.get_preferences_by_key(
            user_id=user_id,
            preference_key=preference_key,
            scope=scope,
        )

        permanent_preferences = [
            preference
            for preference in preferences
            if preference.valid_until is None
            and preference.status == "active"
        ]

        if not permanent_preferences:
            return None

        return max(
            permanent_preferences,
            key=lambda preference: preference.valid_from,
        )

    def _mark_clarification_resolved(
        self,
        clarification: PendingPreferenceClarification,
        status: str,
        resolved_at: datetime,
    ):

        clarification.status = status
        clarification.resolved_at = resolved_at

        self.repository.update(clarification)

    def confirm_pending_clarification(
        self,
        user_id: UUID,
        conversation_id: UUID,
    ):

        clarification = self.repository.get_latest_pending(
            user_id=user_id,
            conversation_id=conversation_id,
        )

        if clarification is None:
            return {
                "status": "not_found",
                "message": "No pending clarification was found.",
            }

        now = datetime.now(timezone.utc)

        if clarification.expires_at <= now:
            self._mark_clarification_resolved(
                clarification=clarification,
                status="expired",
                resolved_at=now,
            )

            return {
                "status": "expired",
                "message": "This clarification has expired.",
            }

        current_preference = (
            self._get_active_permanent_preference(
                user_id=user_id,
                preference_key=clarification.preference_key,
                scope=clarification.scope,
            )
        )

        # Safeguard against confirming an outdated preference change.
        if clarification.previous_preference_id is not None:

            if (
                current_preference is None
                or current_preference.id
                != clarification.previous_preference_id
            ):
                self._mark_clarification_resolved(
                    clarification=clarification,
                    status="rejected",
                    resolved_at=now,
                )

                return {
                    "status": "conflict",
                    "message": (
                        "Your preference has changed since this "
                        "clarification was created. The newer "
                        "preference has been kept."
                    ),
                }

        # If this was a new preference, ensure another preference
        # has not been created while the clarification was pending.
        elif current_preference is not None:

            self._mark_clarification_resolved(
                clarification=clarification,
                status="rejected",
                resolved_at=now,
            )

            return {
                "status": "conflict",
                "message": (
                    "A preference has already been saved for this "
                    "setting. The existing preference has been kept."
                ),
            }

        if clarification.previous_preference_id is not None:

            preference = self.memory_service.update_preference(
                user_id=user_id,
                preference_key=clarification.preference_key,
                canonical_value=clarification.proposed_value,
                original_utterance=(
                    "User confirmed preference change: "
                    f"{clarification.preference_key} = "
                    f"{clarification.proposed_value}"
                ),
                scope=clarification.scope,
            )

        else:

            preference = self.memory_service.create_preference(
                user_id=user_id,
                preference_key=clarification.preference_key,
                canonical_value=clarification.proposed_value,
                original_utterance=(
                    "User confirmed preference: "
                    f"{clarification.preference_key} = "
                    f"{clarification.proposed_value}"
                ),
                scope=clarification.scope,
            )

        self._mark_clarification_resolved(
            clarification=clarification,
            status="confirmed",
            resolved_at=now,
        )

        return {
            "status": "confirmed",
            "message": "Your preference has been updated.",
            "preference": preference,
        }

    def reject_pending_clarification(
        self,
        user_id: UUID,
        conversation_id: UUID,
    ):

        clarification = self.repository.get_latest_pending(
            user_id=user_id,
            conversation_id=conversation_id,
        )

        if clarification is None:
            return {
                "status": "not_found",
                "message": "No pending clarification was found.",
            }

        now = datetime.now(timezone.utc)

        if clarification.expires_at <= now:
            self._mark_clarification_resolved(
                clarification=clarification,
                status="expired",
                resolved_at=now,
            )

            return {
                "status": "expired",
                "message": "This clarification has expired.",
            }

        self._mark_clarification_resolved(
            clarification=clarification,
            status="rejected",
            resolved_at=now,
        )

        return {
            "status": "rejected",
            "message": "Your existing preference has been kept.",
        }
