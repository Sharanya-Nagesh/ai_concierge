
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.schemas.preference_extraction_schema import (
    PreferenceExtractionResult,
)
from app.services.preference_memory_orchestrator import (
    PreferenceMemoryOrchestrator,
)


class FakeExtractionService:

    def __init__(self, result):
        self.result = result

    def extract_preference(self, user_message):
        return self.result


class FakeMemoryService:

    def __init__(self):
        self.created = []
        self.updated = []
        self.temporary = []
        self.existing_preferences = []

    def create_preference(self, **kwargs):
        self.created.append(kwargs)
        return SimpleNamespace(**kwargs)

    def update_preference(self, **kwargs):
        self.updated.append(kwargs)
        return SimpleNamespace(**kwargs)

    def create_temporary_preference(self, **kwargs):
        self.temporary.append(kwargs)
        return SimpleNamespace(**kwargs)

    def get_preferences_by_key(self, **kwargs):
        return self.existing_preferences


def make_extraction(action, **overrides):
    data = {
        "action": action,
        "preference_key": "response_style",
        "canonical_value": "concise",
        "scope": "global",
        "valid_until": None,
        "confidence": 0.95,
        "clarification_question": None,
    }

    data.update(overrides)

    return PreferenceExtractionResult(**data)


def create_orchestrator(extraction):
    extraction_service = FakeExtractionService(extraction)
    memory_service = FakeMemoryService()

    orchestrator = PreferenceMemoryOrchestrator(
        extraction_service=extraction_service,
        memory_service=memory_service,
    )

    return orchestrator, memory_service


def test_create_new_preference():

    extraction = make_extraction("create")

    orchestrator, memory = create_orchestrator(extraction)

    result = orchestrator.process_message(
        user_id=uuid4(),
        user_message="I prefer concise answers.",
    )

    assert result.status == "created"
    assert len(memory.created) == 1
    assert len(memory.updated) == 0


def test_update_existing_preference():

    extraction = make_extraction("update")

    orchestrator, memory = create_orchestrator(extraction)

    result = orchestrator.process_message(
        user_id=uuid4(),
        user_message="From now on, keep answers concise.",
    )

    assert result.status == "updated"
    assert len(memory.updated) == 1
    assert len(memory.created) == 0


def test_create_temporary_preference():

    extraction = make_extraction(
        "temporary",
        valid_until=(
            datetime.now(timezone.utc)
            + timedelta(hours=2)
        ),
    )

    orchestrator, memory = create_orchestrator(extraction)

    result = orchestrator.process_message(
        user_id=uuid4(),
        user_message="Keep answers concise for two hours.",
    )

    assert result.status == "created_temporary"
    assert len(memory.temporary) == 1


def test_ambiguous_preference_requires_clarification():

    extraction = make_extraction(
        "needs_clarification",
        preference_key=None,
        canonical_value=None,
        clarification_question="Do you prefer short or detailed answers?",
    )

    orchestrator, memory = create_orchestrator(extraction)

    result = orchestrator.process_message(
        user_id=uuid4(),
        user_message="I sometimes prefer short answers.",
    )

    assert result.status == "needs_clarification"
    assert len(memory.created) == 0
    assert len(memory.updated) == 0


def test_no_preference_does_not_modify_memory():

    extraction = make_extraction(
        "none",
        preference_key=None,
        canonical_value=None,
    )

    orchestrator, memory = create_orchestrator(extraction)

    result = orchestrator.process_message(
        user_id=uuid4(),
        user_message="What is machine learning?",
    )

    assert result.status == "no_preference"
    assert len(memory.created) == 0


def test_low_confidence_preference_is_not_saved():

    extraction = make_extraction(
        "create",
        confidence=0.50,
    )

    orchestrator, memory = create_orchestrator(extraction)

    result = orchestrator.process_message(
        user_id=uuid4(),
        user_message="Maybe I prefer concise answers.",
    )

    assert result.status == "low_confidence"
    assert len(memory.created) == 0


def test_duplicate_preference_is_not_saved_again():

    extraction = make_extraction("create")

    orchestrator, memory = create_orchestrator(extraction)

    memory.existing_preferences = [
        SimpleNamespace(
            canonical_value="concise",
        )
    ]

    result = orchestrator.process_message(
        user_id=uuid4(),
        user_message="I prefer concise answers.",
    )

    assert result.status == "already_exists"
    assert len(memory.created) == 0


def test_conflicting_preference_requires_confirmation():

    extraction = make_extraction("create")

    orchestrator, memory = create_orchestrator(extraction)

    memory.existing_preferences = [
        SimpleNamespace(
            canonical_value="detailed",
        )
    ]

    result = orchestrator.process_message(
        user_id=uuid4(),
        user_message="I prefer concise answers.",
    )

    assert result.status == "needs_clarification"
    assert len(memory.created) == 0


def test_invalid_confidence_threshold_is_rejected():

    with pytest.raises(ValueError):
        PreferenceMemoryOrchestrator(
            extraction_service=FakeExtractionService(
                make_extraction("none")
            ),
            memory_service=FakeMemoryService(),
            confidence_threshold=1.5,
        )
