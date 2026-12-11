
import hashlib
from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import task1, task2


def test_rate_limit(monkeypatch):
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

    db = TestSession()

    chat_session = task1.ChatSession()
    db.add(chat_session)
    db.commit()
    db.refresh(chat_session)

    key_hash = hashlib.sha256(
        "test-key".encode()
    ).hexdigest()

    for i in range(20):
        db.add(
            task2.ApiKeyRequest(
                key_hash=key_hash,
                created_at=datetime.utcnow()
            )
        )

    db.commit()

    client = TestClient(task2.app)

    response = client.post(
        f"/sessions/{chat_session.id}/chat",
        headers={"x-api-key": "test-key"},
        json={"message": "Hello"}
    )

    assert response.status_code == 429
    assert response.json()["detail"] == "Rate limit exceeded"

    db.close()
    engine.dispose()
