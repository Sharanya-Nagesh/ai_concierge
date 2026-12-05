
from dataclasses import dataclass
from uuid import UUID

from app.schemas.preference_extraction_schema import (
    PreferenceExtractionResult,
)
from app.services.preference_extraction_service import (
    PreferenceExtractionService,
)
from app.services.preference_memory_service import (
    PreferenceMemoryService,
)


@dataclass
class PreferenceOrchestrationResult:
    status: str
    extraction: PreferenceExtractionResult
    message: str
    preference: object | None = None


class PreferenceMemoryOrchestrator:

    def __init__(
        self,
        extraction_service: PreferenceExtractionService,
        memory_service: PreferenceMemoryService,
        confidence_threshold: float = 0.80,
    ):
        if not 0.0 <= confidence_threshold <= 1.0:
            raise ValueError(
                "confidence_threshold must be between 0 and 1"
            )

        self.extraction_service = extraction_service
        self.memory_service = memory_service
        self.confidence_threshold = confidence_threshold

    def process_message(self, user_id: UUID, user_message: str, source_message_id: UUID | None = None) -> PreferenceOrchestrationResult:

        # 1. Extract a structured preference decision.
        extraction = self.extraction_service.extract_preference(
            user_message
        )

        # 2. Handle messages without preferences.
        if extraction.action == "none":
            return PreferenceOrchestrationResult(
                status="no_preference",
                extraction=extraction,
                message="No preference was detected.",
            )

        # 3. Reject low-confidence decisions.
        if extraction.confidence < self.confidence_threshold:
            return PreferenceOrchestrationResult(
                status="low_confidence",
                extraction=extraction,
                message=(
                    "The preference could not be identified "
                    "with sufficient confidence."
                ),
            )

        # 4. Handle ambiguous preferences.
        if extraction.action == "needs_clarification":
            return PreferenceOrchestrationResult(
                status="needs_clarification",
                extraction=extraction,
                message=extraction.clarification_question or (
                    "Please clarify your preference."
                ),
            )

        preference_key = extraction.preference_key
        canonical_value = extraction.canonical_value

        # Pydantic validation guarantees these fields for
        # create, update and temporary actions.
        assert preference_key is not None
        assert canonical_value is not None

        scope = extraction.scope

        # 5. Handle explicit preference updates.
        if extraction.action == "update":

            preference = self.memory_service.update_preference(
                user_id=user_id,
                preference_key=preference_key,
                canonical_value=canonical_value,
                original_utterance=user_message,
                scope=scope,
                source_message_id=source_message_id,
            )

            return PreferenceOrchestrationResult(
                status="updated",
                extraction=extraction,
                message="The preference was updated.",
                preference=preference,
            )

        # 6. Handle temporary preferences.
        if extraction.action == "temporary":

            if extraction.valid_until is None:
                return PreferenceOrchestrationResult(
                    status="needs_clarification",
                    extraction=extraction,
                    message=(
                        "Please clarify when this temporary "
                        "preference should expire."
                    ),
                )

            preference = (
                self.memory_service.create_temporary_preference(
                    user_id=user_id,
                    preference_key=preference_key,
                    canonical_value=canonical_value,
                    original_utterance=user_message,
                    valid_until=extraction.valid_until,
                    scope=scope,
                    source_message_id=source_message_id,
                )
            )

            return PreferenceOrchestrationResult(
                status="created_temporary",
                extraction=extraction,
                message="A temporary preference was saved.",
                preference=preference,
            )

        # 7. Handle new permanent preferences.
        if extraction.action == "create":

            existing_preferences = (
                self.memory_service.get_preferences_by_key(
                    user_id=user_id,
                    preference_key=preference_key,
                    scope=scope,
                )
            )

            if existing_preferences:
                latest_preference = existing_preferences[0]

                # Avoid creating duplicate records.
                if (
                    latest_preference.canonical_value
                    == canonical_value
                ):
                    return PreferenceOrchestrationResult(
                        status="already_exists",
                        extraction=extraction,
                        message=(
                            "This preference is already stored."
                        ),
                        preference=latest_preference,
                    )

                # Do not silently overwrite a conflicting preference.
                return PreferenceOrchestrationResult(
                    status="needs_clarification",
                    extraction=extraction,
                    message=(
                        "A different preference already exists. "
                        "Should I replace it?"
                    ),
                    preference=latest_preference,
                )

            preference = self.memory_service.create_preference(
                user_id=user_id,
                preference_key=preference_key,
                canonical_value=canonical_value,
                original_utterance=user_message,
                scope=scope,
                source_message_id=source_message_id,
            )

            return PreferenceOrchestrationResult(
                status="created",
                extraction=extraction,
                message="A new preference was saved.",
                preference=preference,
            )

        raise ValueError(
            f"Unsupported preference action: {extraction.action}"
        )
