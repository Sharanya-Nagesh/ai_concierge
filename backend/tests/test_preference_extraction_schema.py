
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.schemas.preference_extraction_schema import (
    PreferenceExtractionResult,
)


def test_valid_preference_creation():
    result = PreferenceExtractionResult(
        action="create",
        preference_key="response_style",
        canonical_value="concise",
        confidence=0.95,
    )

    assert result.action == "create"
    assert result.canonical_value == "concise"


def test_valid_temporary_preference():
    result = PreferenceExtractionResult(
        action="temporary",
        preference_key="response_style",
        canonical_value="concise",
        valid_until=datetime.now(timezone.utc) + timedelta(hours=2),
    )

    assert result.action == "temporary"
    assert result.valid_until is not None


def test_temporary_preference_requires_expiry():
    with pytest.raises(ValidationError):
        PreferenceExtractionResult(
            action="temporary",
            preference_key="response_style",
            canonical_value="concise",
        )


def test_create_requires_preference_key():
    with pytest.raises(ValidationError):
        PreferenceExtractionResult(
            action="create",
            canonical_value="concise",
        )


def test_ambiguous_preference_requires_clarification_question():
    with pytest.raises(ValidationError):
        PreferenceExtractionResult(
            action="needs_clarification",
        )


def test_no_preference_detected():
    result = PreferenceExtractionResult(
        action="none",
    )

    assert result.action == "none"
