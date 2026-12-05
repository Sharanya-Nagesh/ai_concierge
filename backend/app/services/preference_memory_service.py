
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.preference_memory import PreferenceMemory
from app.repositories.preference_memory_repository import (
    PreferenceMemoryRepository,
)


class PreferenceMemoryService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = PreferenceMemoryRepository(db)

    # --------------------------------------------------
    # 1. Create a permanent or general preference
    # --------------------------------------------------

    def create_preference(
        self,
        user_id: UUID,
        preference_key: str,
        canonical_value: str,
        original_utterance: str,
        language: str | None = None,
        script: str | None = None,
        scope: str = "global",
        valid_from: datetime | None = None,
        valid_until: datetime | None = None,
        source_message_id: UUID | None = None,
    ) -> PreferenceMemory:

        start_time = valid_from or datetime.now(timezone.utc)

        if valid_until is not None and valid_until < start_time:
            raise ValueError(
                "valid_until cannot be earlier than valid_from"
            )

        preference = PreferenceMemory(
            user_id=user_id,
            preference_key=preference_key,
            canonical_value=canonical_value,
            original_utterance=original_utterance,
            language=language,
            script=script,
            scope=scope,
            valid_from=start_time,
            valid_until=valid_until,
            status="active",
            source_message_id=source_message_id,
        )

        return self.repository.create(preference)

    # --------------------------------------------------
    # 2. Explicitly update an existing preference
    # --------------------------------------------------

    
    def update_preference(
        self,
        user_id: UUID,
        preference_key: str,
        canonical_value: str,
        original_utterance: str,
        scope: str = "global",
        language: str | None = None,
        script: str | None = None,
        source_message_id: UUID | None = None,
    ) -> PreferenceMemory:

        active_preferences = self.repository.get_active_by_key(
            user_id=user_id,
            preference_key=preference_key,
            scope=scope,
        )

        now = datetime.now(timezone.utc)

        # Only permanent preferences should be superseded.
        permanent_preferences = [
            preference
            for preference in active_preferences
            if preference.valid_until is None
        ]

        previous_preference = (
            permanent_preferences[0]
            if permanent_preferences
            else None
        )

        # Preserve temporary preferences.
        for preference in permanent_preferences:
            preference.status = "superseded"
            preference.updated_at = now
            self.repository.update(preference)

        # Create the new permanent preference.
        new_preference = PreferenceMemory(
            user_id=user_id,
            preference_key=preference_key,
            canonical_value=canonical_value,
            original_utterance=original_utterance,
            language=language,
            script=script,
            scope=scope,
            valid_from=now,
            valid_until=None,
            status="active",
            supersedes_id=(
                previous_preference.id
                if previous_preference
                else None
            ),
            source_message_id=source_message_id,
        )

        return self.repository.create(new_preference)


    # --------------------------------------------------
    # 3. Create a temporary preference
    # --------------------------------------------------

    def create_temporary_preference(
        self,
        user_id: UUID,
        preference_key: str,
        canonical_value: str,
        original_utterance: str,
        valid_until: datetime,
        scope: str = "global",
        language: str | None = None,
        script: str | None = None,
        source_message_id: UUID | None = None,
    ) -> PreferenceMemory:

        now = datetime.now(timezone.utc)

        if valid_until.tzinfo is None:
            raise ValueError(
                "valid_until must be timezone-aware"
            )

        if valid_until <= now:
            raise ValueError(
                "Temporary preference expiration must be in the future"
            )

        preference = PreferenceMemory(
            user_id=user_id,
            preference_key=preference_key,
            canonical_value=canonical_value,
            original_utterance=original_utterance,
            language=language,
            script=script,
            scope=scope,
            valid_from=now,
            valid_until=valid_until,
            status="active",
            source_message_id=source_message_id,
        )

        return self.repository.create(preference)

    # --------------------------------------------------
    # 4. Retrieve all active preferences
    # --------------------------------------------------

    def get_active_preferences(
        self,
        user_id: UUID,
        scope: str | None = None,
    ) -> list[PreferenceMemory]:

        return self.repository.get_active_preferences(
            user_id=user_id,
            scope=scope,
        )

    # --------------------------------------------------
    # 5. Retrieve preferences by key
    # --------------------------------------------------

    def get_preferences_by_key(
        self,
        user_id: UUID,
        preference_key: str,
        scope: str | None = None,
    ) -> list[PreferenceMemory]:

        return self.repository.get_active_by_key(
            user_id=user_id,
            preference_key=preference_key,
            scope=scope,
        )

    # --------------------------------------------------
    # 6. Determine the effective preference
    # --------------------------------------------------

    
    def _select_effective_preference(
        self,
        preferences: list[PreferenceMemory],
        now: datetime,
    ) -> PreferenceMemory | None:

        valid_preferences = [
            preference
            for preference in preferences
            if preference.valid_from <= now
            and (
                preference.valid_until is None
                or preference.valid_until >= now
            )
        ]

        if not valid_preferences:
            return None

        # A temporary preference takes priority
        # within the selected scope.
        temporary_preferences = [
            preference
            for preference in valid_preferences
            if preference.valid_until is not None
        ]

        if temporary_preferences:
            return max(
                temporary_preferences,
                key=lambda preference: preference.valid_from,
            )

        return max(
            valid_preferences,
            key=lambda preference: preference.valid_from,
        )

    def get_effective_preference(
        self,
        user_id: UUID,
        preference_key: str,
        scope: str = "global",
    ) -> PreferenceMemory | None:

        now = datetime.now(timezone.utc)

        # First, look for an exact scope match.
        scoped_preferences = self.repository.get_active_by_key(
            user_id=user_id,
            preference_key=preference_key,
            scope=scope,
        )

        effective_preference = self._select_effective_preference(
            scoped_preferences,
            now,
        )

        if effective_preference is not None:
            return effective_preference

        # If no valid scoped preference exists,
        # fall back to the global preference.
        if scope != "global":
            global_preferences = self.repository.get_active_by_key(
                user_id=user_id,
                preference_key=preference_key,
                scope="global",
            )

            return self._select_effective_preference(
                global_preferences,
                now,
            )

        return None
