
import pytest
from fastapi import HTTPException
from app import task1


def test_valid_api_key(monkeypatch):
    monkeypatch.setattr(task1, "API_KEY", "test-key")

    result = task1.verify_api_key("test-key")

    assert result is None


def test_invalid_api_key(monkeypatch):
    monkeypatch.setattr(task1, "API_KEY", "test-key")

    with pytest.raises(HTTPException) as error:
        task1.verify_api_key("wrong-key")

    assert error.value.status_code == 401
    assert error.value.detail == "Invalid API key"
