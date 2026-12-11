
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import task1, task2


def setup_database(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )

    task1.Base.metadata.create_all(bind=engine)

    TestSession = sessionmaker(bind=engine)

    monkeypatch.setattr(task1, "SessionLocal", TestSession)
    monkeypatch.setattr(task2, "SessionLocal", TestSession)
    monkeypatch.setattr(task1, "API_KEY", "test-key")

    return engine, TestSession


def test_session_isolation(monkeypatch):
    engine, TestSession = setup_database(monkeypatch)

    db = TestSession()

    session1 = task1.ChatSession()
    session2 = task1.ChatSession()

    db.add_all([session1, session2])
    db.commit()

    db.add_all([
        task1.Message(
            session_id=session1.id,
            role="user",
            content="Message from Session 1"
        ),
        task1.Message(
            session_id=session2.id,
            role="user",
            content="Message from Session 2"
        )
    ])

    db.commit()

    messages = task1.get_messages(session1.id, "test-key")

    assert len(messages) == 1
    assert messages[0].content == "Message from Session 1"

    db.close()
    engine.dispose()


def test_nonexistent_session(monkeypatch):
    engine, TestSession = setup_database(monkeypatch)

    with pytest.raises(HTTPException) as error:
        task1.get_messages(99999, "test-key")

    assert error.value.status_code == 404

    engine.dispose()


def test_create_and_delete_session(monkeypatch):
    engine, TestSession = setup_database(monkeypatch)

    client = TestClient(task1.app)

    response = client.post(
        "/sessions",
        headers={"x-api-key": "test-key"}
    )

    assert response.status_code == 200

    session_id = response.json()["session_id"]

    response = client.delete(
        f"/sessions/{session_id}",
        headers={"x-api-key": "test-key"}
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Session deleted successfully"

    response = client.get(
        f"/sessions/{session_id}/messages",
        headers={"x-api-key": "test-key"}
    )

    assert response.status_code == 404

    engine.dispose()


def test_load_chat_history(monkeypatch):
    engine, TestSession = setup_database(monkeypatch)

    db = TestSession()

    chat_session = task1.ChatSession()
    db.add(chat_session)
    db.commit()

    for i in range(12):
        db.add(
            task1.Message(
                session_id=chat_session.id,
                role="user",
                content=f"Message {i}"
            )
        )

    db.commit()

    history = task1.load_chat_history(chat_session.id)

    assert len(history) == 10
    assert history[0]["content"] == "Message 2"
    assert history[-1]["content"] == "Message 11"

    db.close()
    engine.dispose()


def test_create_session_task2(monkeypatch):
    engine, TestSession = setup_database(monkeypatch)

    client = TestClient(task2.app)

    response = client.post(
        "/sessions",
        headers={"x-api-key": "test-key"}
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Session created successfully"
    assert response.json()["session_id"] is not None

    engine.dispose()


def test_chat_with_missing_session(monkeypatch):
    engine, TestSession = setup_database(monkeypatch)

    client = TestClient(task2.app)

    response = client.post(
        "/sessions/99999/chat",
        headers={"x-api-key": "test-key"},
        json={"message": "Hello"}
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Session not found"

    engine.dispose()
