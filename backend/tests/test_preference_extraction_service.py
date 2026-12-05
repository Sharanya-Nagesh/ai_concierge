
import json

import pytest

from app.services.preference_extraction_service import (
    PreferenceExtractionService,
    PreferenceExtractionError,
)


class FakeLLMService:

    def __init__(self, response):
        self.response = response
        self.received_messages = None

    def generate_response(self, messages):
        self.received_messages = messages
        return self.response


def test_extract_new_preference():

    fake_llm = FakeLLMService(
        json.dumps({
            "action": "create",
            "preference_key": "response_style",
            "canonical_value": "detailed",
            "scope": "global",
            "valid_until": None,
            "confidence": 0.95,
            "clarification_question": None,
        })
    )

    service = PreferenceExtractionService(fake_llm)

    result = service.extract_preference(
        "I prefer detailed explanations."
    )

    assert result.action == "create"
    assert result.preference_key == "response_style"
    assert result.canonical_value == "detailed"


def test_extract_explicit_preference_update():

    fake_llm = FakeLLMService(
        json.dumps({
            "action": "update",
            "preference_key": "response_style",
            "canonical_value": "concise",
            "scope": "global",
            "valid_until": None,
            "confidence": 0.96,
            "clarification_question": None,
        })
    )

    service = PreferenceExtractionService(fake_llm)

    result = service.extract_preference(
        "From now on, keep your answers concise."
    )

    assert result.action == "update"
    assert result.canonical_value == "concise"


def test_extract_temporary_preference():

    fake_llm = FakeLLMService(
        json.dumps({
            "action": "temporary",
            "preference_key": "response_style",
            "canonical_value": "concise",
            "scope": "global",
            "valid_until": "2027-01-01T18:00:00+05:30",
            "confidence": 0.90,
            "clarification_question": None,
        })
    )

    service = PreferenceExtractionService(fake_llm)

    result = service.extract_preference(
        "Keep answers concise for today."
    )

    assert result.action == "temporary"
    assert result.valid_until is not None
    assert result.valid_until.tzinfo is not None


def test_extract_ambiguous_preference():

    fake_llm = FakeLLMService(
        json.dumps({
            "action": "needs_clarification",
            "preference_key": None,
            "canonical_value": None,
            "scope": "global",
            "valid_until": None,
            "confidence": 0.80,
            "clarification_question": (
                "Would you prefer concise or detailed explanations?"
            ),
        })
    )

    service = PreferenceExtractionService(fake_llm)

    result = service.extract_preference(
        "Sometimes I like short answers, sometimes detailed ones."
    )

    assert result.action == "needs_clarification"
    assert result.clarification_question is not None


def test_no_preference_detected():

    fake_llm = FakeLLMService(
        json.dumps({
            "action": "none",
            "preference_key": None,
            "canonical_value": None,
            "scope": "global",
            "valid_until": None,
            "confidence": 0.98,
            "clarification_question": None,
        })
    )

    service = PreferenceExtractionService(fake_llm)

    result = service.extract_preference(
        "What is machine learning?"
    )

    assert result.action == "none"


def test_invalid_json_raises_extraction_error():

    fake_llm = FakeLLMService(
        "This is not valid JSON"
    )

    service = PreferenceExtractionService(fake_llm)

    with pytest.raises(PreferenceExtractionError):
        service.extract_preference(
            "I prefer concise explanations."
        )


def test_markdown_json_code_fence_is_supported():

    response = """```json
{
    "action": "create",
    "preference_key": "response_style",
    "canonical_value": "concise",
    "scope": "global",
    "valid_until": null,
    "confidence": 0.95,
    "clarification_question": null
}
```"""

    fake_llm = FakeLLMService(response)

    service = PreferenceExtractionService(fake_llm)

    result = service.extract_preference(
        "I prefer concise explanations."
    )

    assert result.action == "create"
    assert result.canonical_value == "concise"

def test_llm_provider_failure_raises_extraction_error():

    from app.services.llm_provider import LLMProviderError

    class FailingLLMService:

        def generate_response(self, messages):
            raise LLMProviderError("Provider unavailable")

    service = PreferenceExtractionService(
        FailingLLMService()
    )

    with pytest.raises(PreferenceExtractionError):
        service.extract_preference(
            "I prefer concise explanations."
        )