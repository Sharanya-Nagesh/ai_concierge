
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class PreferenceExtractionResult(BaseModel):
    """
    Structured result returned by the preference extraction LLM.
    """

    action: Literal[
        "create",
        "update",
        "temporary",
        "needs_clarification",
        "none",
    ]

    preference_key: str | None = None
    canonical_value: str | None = None

    scope: str = "global"

    valid_until: datetime | None = None

    confidence: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
    )

    clarification_question: str | None = None

    @model_validator(mode="after")
    def validate_extraction(self):

        if self.action in {"create", "update", "temporary"}:

            if not self.preference_key:
                raise ValueError(
                    "preference_key is required for preference actions"
                )

            if not self.canonical_value:
                raise ValueError(
                    "canonical_value is required for preference actions"
                )

        if self.action == "temporary":

            if self.valid_until is None:
                raise ValueError(
                    "valid_until is required for temporary preferences"
                )

            if self.valid_until.tzinfo is None:
                raise ValueError(
                    "valid_until must be timezone-aware"
                )

        if self.action == "needs_clarification":
            if not self.clarification_question:
                raise ValueError(
                    "A clarification question is required"
                )

        return self
