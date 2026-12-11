
import os
import hashlib
from datetime import datetime, timedelta

from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import Column, Integer, String, DateTime

from google import genai
from tenacity import retry, stop_after_attempt, wait_exponential

from app.task1 import (
    Base,
    SessionLocal,
    ChatSession,
    Message,
    verify_api_key,
    load_chat_history
)

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = "gemini-3.5-flash-lite"

INPUT_COST = float(os.getenv("GEMINI_INPUT_COST_PER_1M", "0"))
OUTPUT_COST = float(os.getenv("GEMINI_OUTPUT_COST_PER_1M", "0"))

client = genai.Client(api_key=GEMINI_API_KEY)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)


class ApiKeyRequest(Base):
    __tablename__ = "api_key_requests"

    id = Column(Integer, primary_key=True, index=True)
    key_hash = Column(String, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


Base.metadata.create_all(bind=SessionLocal.kw["bind"])


class ChatRequest(BaseModel):
    message: str


@app.post("/sessions")
def create_session(api_key: str = Depends(verify_api_key)):
    db = SessionLocal()

    try:
        new_session = ChatSession()
        db.add(new_session)
        db.commit()
        db.refresh(new_session)

        return {
            "message": "Session created successfully",
            "session_id": new_session.id
        }

    finally:
        db.close()


@app.get("/sessions")
def get_sessions(api_key: str = Depends(verify_api_key)):
    db = SessionLocal()

    try:
        sessions = db.query(ChatSession).order_by(
            ChatSession.id.desc()
        ).all()

        return sessions

    finally:
        db.close()


@app.get("/sessions/{session_id}/messages")
def get_messages(session_id: int, api_key: str = Depends(verify_api_key)):
    db = SessionLocal()

    try:
        chat_session = db.query(ChatSession).filter(
            ChatSession.id == session_id
        ).first()

        if chat_session is None:
            raise HTTPException(status_code=404, detail="Session not found")

        messages = db.query(Message).filter(
            Message.session_id == session_id
        ).all()

        return messages

    finally:
        db.close()


@app.delete("/sessions/{session_id}")
def delete_session(session_id: int, api_key: str = Depends(verify_api_key)):
    db = SessionLocal()

    try:
        chat_session = db.query(ChatSession).filter(
            ChatSession.id == session_id
        ).first()

        if chat_session is None:
            raise HTTPException(status_code=404, detail="Session not found")

        db.query(Message).filter(
            Message.session_id == session_id
        ).delete()

        db.delete(chat_session)
        db.commit()

        return {"message": "Session deleted successfully"}

    finally:
        db.close()


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10)
)
def get_gemini_stream(contents):
    return client.models.generate_content_stream(
        model=MODEL,
        contents=contents
    )


@app.post("/sessions/{session_id}/chat")
def chat(
    session_id: int,
    request: ChatRequest,
    x_api_key: str = Header(...),
    api_key: str = Depends(verify_api_key)
):
    db = SessionLocal()

    try:
        chat_session = db.query(ChatSession).filter(
            ChatSession.id == session_id
        ).first()

        if chat_session is None:
            raise HTTPException(status_code=404, detail="Session not found")

        key_hash = hashlib.sha256(
            x_api_key.encode()
        ).hexdigest()

        one_hour_ago = datetime.utcnow() - timedelta(hours=1)

        message_count = db.query(ApiKeyRequest).filter(
            ApiKeyRequest.key_hash == key_hash,
            ApiKeyRequest.created_at >= one_hour_ago
        ).count()

        if message_count >= 20:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded",
                headers={"Retry-After": "3600"}
            )

        user_message = Message(
            session_id=session_id,
            role="user",
            content=request.message,
            tokens=0
        )

        rate_record = ApiKeyRequest(key_hash=key_hash)

        db.add(user_message)
        db.add(rate_record)
        db.commit()
        db.refresh(user_message)

        user_message_id = user_message.id

    finally:
        db.close()

    history = load_chat_history(session_id)

    contents = []

    for message in history:
        role = "model" if message["role"] == "assistant" else "user"

        contents.append({
            "role": role,
            "parts": [{"text": message["content"]}]
        })

    try:
        input_tokens = client.models.count_tokens(
            model=MODEL,
            contents=contents
        ).total_tokens or 0

        stream = get_gemini_stream(contents)

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Unable to connect to the AI service. Please try again."
        )

    def generate():
        full_response = ""

        try:
            for chunk in stream:
                if chunk.text:
                    full_response += chunk.text
                    yield chunk.text

            output_tokens = client.models.count_tokens(
                model=MODEL,
                contents=full_response
            ).total_tokens or 0

            db = SessionLocal()

            try:
                user_message = db.query(Message).filter(
                    Message.id == user_message_id
                ).first()

                if user_message:
                    user_message.tokens = input_tokens

                assistant_message = Message(
                    session_id=session_id,
                    role="assistant",
                    content=full_response,
                    tokens=output_tokens
                )

                db.add(assistant_message)
                db.commit()

            finally:
                db.close()

        except Exception:
            yield "\nUnable to complete the response. Please try again."

    return StreamingResponse(
        generate(),
        media_type="text/plain"
    )


@app.get("/sessions/{session_id}/usage")
def get_session_usage(
    session_id: int,
    api_key: str = Depends(verify_api_key)
):
    db = SessionLocal()

    try:
        chat_session = db.query(ChatSession).filter(
            ChatSession.id == session_id
        ).first()

        if chat_session is None:
            raise HTTPException(status_code=404, detail="Session not found")

        messages = db.query(Message).filter(
            Message.session_id == session_id
        ).all()

        input_tokens = sum(
            message.tokens or 0 for message in messages
            if message.role == "user"
        )

        output_tokens = sum(
            message.tokens or 0 for message in messages
            if message.role == "assistant"
        )

        cost = (
            input_tokens * INPUT_COST +
            output_tokens * OUTPUT_COST
        ) / 1000000

        return {
            "session_id": session_id,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
            "estimated_cost": round(cost, 8)
        }

    finally:
        db.close()
