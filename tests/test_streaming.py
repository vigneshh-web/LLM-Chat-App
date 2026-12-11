
from types import SimpleNamespace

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


def test_mocked_streaming(monkeypatch):
    engine, TestSession = setup_database(monkeypatch)

    db = TestSession()
    chat_session = task1.ChatSession()
    db.add(chat_session)
    db.commit()
    db.refresh(chat_session)

    session_id = chat_session.id
    db.close()

    def mock_stream(contents):
        return iter([
            SimpleNamespace(text="Hello "),
            SimpleNamespace(text="from "),
            SimpleNamespace(text="Gemini!")
        ])

    def mock_count_tokens(**kwargs):
        return SimpleNamespace(total_tokens=5)

    monkeypatch.setattr(task2, "get_gemini_stream", mock_stream)
    monkeypatch.setattr(
        task2.client.models,
        "count_tokens",
        mock_count_tokens
    )

    client = TestClient(task2.app)

    response = client.post(
        f"/sessions/{session_id}/chat",
        headers={"x-api-key": "test-key"},
        json={"message": "Say hello"}
    )

    assert response.status_code == 200
    assert response.text == "Hello from Gemini!"

    db = TestSession()

    messages = db.query(task1.Message).filter(
        task1.Message.session_id == session_id
    ).all()

    assert len(messages) == 2
    assert messages[0].content == "Say hello"
    assert messages[1].content == "Hello from Gemini!"

    db.close()
    engine.dispose()


def test_streaming_error(monkeypatch):
    engine, TestSession = setup_database(monkeypatch)

    db = TestSession()
    chat_session = task1.ChatSession()
    db.add(chat_session)
    db.commit()
    db.refresh(chat_session)

    session_id = chat_session.id
    db.close()

    def mock_count_tokens(**kwargs):
        return SimpleNamespace(total_tokens=5)

    def mock_failed_stream(contents):
        def generate():
            yield SimpleNamespace(text="Hello ")
            raise Exception("Streaming failed")

        return generate()

    monkeypatch.setattr(
        task2,
        "get_gemini_stream",
        mock_failed_stream
    )
    monkeypatch.setattr(
        task2.client.models,
        "count_tokens",
        mock_count_tokens
    )

    client = TestClient(task2.app)

    response = client.post(
        f"/sessions/{session_id}/chat",
        headers={"x-api-key": "test-key"},
        json={"message": "Hello"}
    )

    assert response.status_code == 200
    assert "Unable to complete the response" in response.text

    engine.dispose()


def test_gemini_connection_error(monkeypatch):
    engine, TestSession = setup_database(monkeypatch)

    db = TestSession()
    chat_session = task1.ChatSession()
    db.add(chat_session)
    db.commit()
    db.refresh(chat_session)

    session_id = chat_session.id
    db.close()

    def mock_count_tokens(**kwargs):
        return SimpleNamespace(total_tokens=5)

    def mock_failed_connection(contents):
        raise Exception("Gemini unavailable")

    monkeypatch.setattr(
        task2.client.models,
        "count_tokens",
        mock_count_tokens
    )
    monkeypatch.setattr(
        task2,
        "get_gemini_stream",
        mock_failed_connection
    )

    client = TestClient(task2.app)

    response = client.post(
        f"/sessions/{session_id}/chat",
        headers={"x-api-key": "test-key"},
        json={"message": "Hello"}
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "Unable to connect to the AI service. Please try again."

    engine.dispose()
