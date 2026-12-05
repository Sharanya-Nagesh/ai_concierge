
from datetime import datetime, timezone, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import get_db

from app.services.pending_preference_clarification_service import (
    PendingPreferenceClarificationService,
)


def create_test_user(client: TestClient):
    response = client.post(
        "/auth/register",
        json={
            "email": f"clarification_{datetime.now(timezone.utc).timestamp()}@example.com",
            "full_name": "Clarification Test User",
            "password": "testpassword123",
        },
    )

    assert response.status_code == 201

    user = response.json()

    login_response = client.post(
        "/auth/login",
        json={
            "email": user["email"],
            "password": "testpassword123",
        },
    )

    assert login_response.status_code == 200

    token = login_response.json()["access_token"]

    headers = {
        "Authorization": f"Bearer {token}"
    }

    return user, headers


def create_test_conversation(client, headers):
    response = client.post(
        "/chat/",
        headers=headers,
        json={"message": "Hello"},
    )

    assert response.status_code == 200

    return response.json()["conversation_id"]


def get_test_db():
    db_generator = app.dependency_overrides[get_db]()
    db = next(db_generator)

    return db_generator, db


def test_create_pending_clarification(client: TestClient):
    user, headers = create_test_user(client)
    conversation_id = create_test_conversation(client, headers)

    db_generator, db = get_test_db()

    try:
        service = PendingPreferenceClarificationService(db)

        clarification = service.create_pending_clarification(
            user_id=UUID(user["id"]),
            conversation_id=UUID(conversation_id),
            preference_key="response_style",
            proposed_value="concise",
            clarification_question=(
                "Should I replace your existing preference?"
            ),
            expiration_hours=24,
        )

        assert clarification.preference_key == "response_style"
        assert clarification.proposed_value == "concise"
        assert clarification.status == "pending"
        assert clarification.expires_at > clarification.created_at

    finally:
        db_generator.close()


def test_create_pending_clarification_rejects_invalid_expiration(
    client: TestClient,
):
    user, headers = create_test_user(client)
    conversation_id = create_test_conversation(client, headers)

    db_generator, db = get_test_db()

    try:
        service = PendingPreferenceClarificationService(db)

        with pytest.raises(ValueError):
            service.create_pending_clarification(
                user_id=UUID(user["id"]),
                conversation_id=UUID(conversation_id),
                preference_key="response_style",
                proposed_value="concise",
                clarification_question="Should I replace it?",
                expiration_hours=0,
            )

    finally:
        db_generator.close()


def test_get_latest_pending_clarification(client: TestClient):
    user, headers = create_test_user(client)
    conversation_id = create_test_conversation(client, headers)

    db_generator, db = get_test_db()

    try:
        service = PendingPreferenceClarificationService(db)

        created = service.create_pending_clarification(
            user_id=UUID(user["id"]),
            conversation_id=UUID(conversation_id),
            preference_key="response_style",
            proposed_value="concise",
            clarification_question="Should I replace it?",
        )

        result = service.get_latest_pending(
            user_id=UUID(user["id"]),
            conversation_id=UUID(conversation_id),
        )

        assert result is not None
        assert result.id == created.id

    finally:
        db_generator.close()


def test_confirm_without_pending_clarification(client: TestClient):
    user, headers = create_test_user(client)
    conversation_id = create_test_conversation(client, headers)

    db_generator, db = get_test_db()

    try:
        service = PendingPreferenceClarificationService(db)

        result = service.confirm_pending_clarification(
            user_id=UUID(user["id"]),
            conversation_id=UUID(conversation_id),
        )

        assert result["status"] == "not_found"

    finally:
        db_generator.close()


def test_reject_without_pending_clarification(client: TestClient):
    user, headers = create_test_user(client)
    conversation_id = create_test_conversation(client, headers)

    db_generator, db = get_test_db()

    try:
        service = PendingPreferenceClarificationService(db)

        result = service.reject_pending_clarification(
            user_id=UUID(user["id"]),
            conversation_id=UUID(conversation_id),
        )

        assert result["status"] == "not_found"

    finally:
        db_generator.close()


def test_expired_clarification_is_marked_expired(client: TestClient):
    user, headers = create_test_user(client)
    conversation_id = create_test_conversation(client, headers)

    db_generator, db = get_test_db()

    try:
        service = PendingPreferenceClarificationService(db)

        clarification = service.create_pending_clarification(
            user_id=UUID(user["id"]),
            conversation_id=UUID(conversation_id),
            preference_key="response_style",
            proposed_value="concise",
            clarification_question="Should I replace it?",
        )

        clarification.expires_at = (
            datetime.now(timezone.utc) - timedelta(hours=1)
        )

        service.repository.update(clarification)

        result = service.confirm_pending_clarification(
            user_id=UUID(user["id"]),
            conversation_id=UUID(conversation_id),
        )

        assert result["status"] == "expired"
        assert clarification.status == "expired"
        assert clarification.resolved_at is not None

    finally:
        db_generator.close()
