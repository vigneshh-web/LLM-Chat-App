
import os
from datetime import datetime

from dotenv import load_dotenv
from fastapi import FastAPI, Depends, Header, HTTPException
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
API_KEY = os.getenv("API_KEY")

engine = create_engine(DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://"))

Base = declarative_base()

SessionLocal = sessionmaker(bind=engine)


class ChatSession(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("sessions.id"))
    role = Column(String)
    content = Column(Text)
    tokens = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)


Base.metadata.create_all(bind=engine)

app = FastAPI()


def verify_api_key(x_api_key: str = Header(...)):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")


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


def load_chat_history(session_id, window_size=10):
    db = SessionLocal()

    try:
        messages = db.query(Message).filter(
            Message.session_id == session_id
        ).order_by(Message.id.asc()).all()

        chat_history = []

        for message in messages:
            chat_history.append({
                "role": message.role,
                "content": message.content
            })

        return chat_history[-window_size:]

    finally:
        db.close()
