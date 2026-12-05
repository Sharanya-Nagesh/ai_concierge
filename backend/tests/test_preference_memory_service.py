
from types import SimpleNamespace
from uuid import uuid4

from app.services import preference_memory_service as service_module
from app.services.preference_memory_service import (
    PreferenceMemoryService,
)
from app.core.database import get_db
from app.main import app
from app.models.preference_memory import PreferenceMemory
from datetime import datetime, timedelta, timezone


class FakePreferenceRepository:

    def __init__(self, db):
        self.records = []
        self.active_preferences = []

    def create(self, preference):
        if preference.id is None:
            preference.id = uuid4()

        self.records.append(preference)
        return preference

    def get_active_by_key(self, user_id, preference_key, scope=None):
        return self.active_preferences

    def update(self, preference):
        return preference

    def get_active_preferences(self, user_id, scope=None):
        return self.active_preferences


def test_create_preference(monkeypatch):

    monkeypatch.setattr(
        service_module,
        "PreferenceMemoryRepository",
        FakePreferenceRepository,
    )

    service = PreferenceMemoryService(db=None)

    user_id = uuid4()

    preference = service.create_preference(
        user_id=user_id,
        preference_key="response_style",
        canonical_value="detailed",
        original_utterance="I prefer detailed explanations.",
    )

    assert preference.user_id == user_id
    assert preference.preference_key == "response_style"
    assert preference.canonical_value == "detailed"
    assert preference.status == "active"


def test_explicit_preference_update_supersedes_old_preference(
    monkeypatch,
):

    monkeypatch.setattr(
        service_module,
        "PreferenceMemoryRepository",
        FakePreferenceRepository,
    )

    service = PreferenceMemoryService(db=None)

    user_id = uuid4()

    old_preference = SimpleNamespace(
        id=uuid4(),
        user_id=user_id,
        preference_key="response_style",
        canonical_value="detailed",
        status="active",
        updated_at=None,
        valid_until=None,
    )

    service.repository.active_preferences = [old_preference]

    new_preference = service.update_preference(
        user_id=user_id,
        preference_key="response_style",
        canonical_value="concise",
        original_utterance="From now on, give me concise explanations.",
    )

    assert old_preference.status == "superseded"

    assert new_preference.status == "active"
    assert new_preference.canonical_value == "concise"

    assert new_preference.supersedes_id == old_preference.id


def test_preference_update_persists_in_database(client):
    from uuid import UUID

    from app.services.preference_memory_service import (
        PreferenceMemoryService,
    )

    # Create a real user through the API.
    response = client.post(
        "/auth/register",
        json={
            "email": f"memory_{uuid4()}@example.com",
            "full_name": "Preference Test User",
            "password": "testpassword123",
        },
    )

    assert response.status_code == 201

    user_id = UUID(response.json()["id"])

    # Obtain the test database session.
    db_generator = app.dependency_overrides[get_db]()
    db = next(db_generator)

    try:
        service = PreferenceMemoryService(db)

        # Store the initial preference.
        old_preference = service.create_preference(
            user_id=user_id,
            preference_key="response_style",
            canonical_value="detailed",
            original_utterance="I prefer detailed explanations.",
        )

        # Explicitly update the preference.
        new_preference = service.update_preference(
            user_id=user_id,
            preference_key="response_style",
            canonical_value="concise",
            original_utterance=(
                "From now on, give me concise explanations."
            ),
        )

        # Verify the database records.
        db.refresh(old_preference)
        db.refresh(new_preference)

        assert old_preference.status == "superseded"
        assert new_preference.status == "active"

        assert new_preference.canonical_value == "concise"
        assert new_preference.supersedes_id == old_preference.id

        # Verify that both records still exist.
        records = (
            db.query(PreferenceMemory)
            .filter(PreferenceMemory.user_id == user_id)
            .all()
        )

        assert len(records) == 2

    finally:
        db_generator.close()


def test_scope_specific_preference_overrides_global(monkeypatch):

    monkeypatch.setattr(
        service_module,
        "PreferenceMemoryRepository",
        FakePreferenceRepository,
    )

    service = PreferenceMemoryService(db=None)

    now = datetime.now(timezone.utc)

    global_preference = SimpleNamespace(
        canonical_value="detailed",
        valid_from=now - timedelta(days=5),
        valid_until=None,
    )

    exam_preference = SimpleNamespace(
        canonical_value="concise",
        valid_from=now - timedelta(days=1),
        valid_until=None,
    )

    def mock_get_active_by_key(
        user_id,
        preference_key,
        scope=None,
    ):
        if scope == "exam":
            return [exam_preference]

        if scope == "global":
            return [global_preference]

        return []

    service.repository.get_active_by_key = mock_get_active_by_key

    result = service.get_effective_preference(
        uuid4(),
        "response_style",
        scope="exam",
    )

    assert result.canonical_value == "concise"


def test_global_preference_used_when_scope_has_no_preference(
    monkeypatch,
):

    monkeypatch.setattr(
        service_module,
        "PreferenceMemoryRepository",
        FakePreferenceRepository,
    )

    service = PreferenceMemoryService(db=None)

    now = datetime.now(timezone.utc)

    global_preference = SimpleNamespace(
        canonical_value="detailed",
        valid_from=now - timedelta(days=5),
        valid_until=None,
    )

    service.repository.get_active_by_key = (
        lambda user_id, preference_key, scope=None:
        [global_preference] if scope == "global" else []
    )

    result = service.get_effective_preference(
        uuid4(),
        "response_style",
        scope="research",
    )

    assert result.canonical_value == "detailed"


def test_permanent_preference_is_selected(monkeypatch):
    monkeypatch.setattr(
        service_module,
        "PreferenceMemoryRepository",
        FakePreferenceRepository,
    )

    service = PreferenceMemoryService(db=None)

    now = datetime.now(timezone.utc)

    permanent = SimpleNamespace(
        canonical_value="detailed",
        valid_from=now - timedelta(days=5),
        valid_until=None,
    )

    service.repository.get_active_by_key = (
        lambda **kwargs: [permanent]
    )

    result = service.get_effective_preference(
        uuid4(), "response_style"
    )

    assert result.canonical_value == "detailed"


def test_temporary_preference_takes_priority(monkeypatch):
    monkeypatch.setattr(
        service_module,
        "PreferenceMemoryRepository",
        FakePreferenceRepository,
    )

    service = PreferenceMemoryService(db=None)

    now = datetime.now(timezone.utc)

    permanent = SimpleNamespace(
        canonical_value="detailed",
        valid_from=now - timedelta(days=5),
        valid_until=None,
    )

    temporary = SimpleNamespace(
        canonical_value="concise",
        valid_from=now - timedelta(hours=1),
        valid_until=now + timedelta(days=1),
    )

    service.repository.get_active_by_key = (
        lambda **kwargs: [permanent, temporary]
    )

    result = service.get_effective_preference(
        uuid4(), "response_style"
    )

    assert result.canonical_value == "concise"


def test_permanent_preference_restored_after_expiry(monkeypatch):
    monkeypatch.setattr(
        service_module,
        "PreferenceMemoryRepository",
        FakePreferenceRepository,
    )

    service = PreferenceMemoryService(db=None)

    now = datetime.now(timezone.utc)

    permanent = SimpleNamespace(
        canonical_value="detailed",
        valid_from=now - timedelta(days=5),
        valid_until=None,
    )

    expired_temporary = SimpleNamespace(
        canonical_value="concise",
        valid_from=now - timedelta(days=2),
        valid_until=now - timedelta(hours=1),
    )

    service.repository.get_active_by_key = (
        lambda **kwargs: [permanent, expired_temporary]
    )

    result = service.get_effective_preference(
        uuid4(), "response_style"
    )

    assert result.canonical_value == "detailed"
