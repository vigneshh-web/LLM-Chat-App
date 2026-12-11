
# AI Chat Application

## Project Overview

This project is an AI-powered chat application built using FastAPI, Gemini API, PostgreSQL and HTML, CSS and JavaScript.

It supports multiple chat sessions, stores conversation history, streams AI responses, protects API endpoints using API-key authentication and limits requests to 20 messages per API key per hour.

## Project Architecture

```text
Day5/
│
├── app/
│   ├── __init__.py
│   ├── task1.py
│   └── task2.py
│
├── frontend/
│   └── index.html
│
├── tests/
│   ├── test_auth.py
│   ├── test_session.py
│   ├── test_rate_limit.py
│   └── test_streaming.py
│
├── .env
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

### Backend

- `task1.py`: Database connection, session management, message storage, API-key authentication and chat history.
- `task2.py`: Gemini integration, streaming responses, rate limiting, token tracking and usage reporting.

### Frontend

- `index.html`: Chat interface with session list, API-key settings, message input and streaming responses.

### Database

PostgreSQL is used to store chat sessions, messages, token usage and API-key request records.

## Setup Instructions

### 1. Clone the repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd Day5
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it on Windows:

```bash
.venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root using `.env.example` as a reference.

Add your PostgreSQL database URL, application API key and Gemini API key.

### 5. Start the backend

```bash
uvicorn app.task2:app --reload
```

The backend runs at:

`http://127.0.0.1:8000`

API documentation:

`http://127.0.0.1:8000/docs`

### 6. Start the frontend

Open `frontend/index.html` using VS Code Live Server or another local HTTP server.

Enter your API key in the frontend settings before starting a chat.

## API Endpoints

| Method | Endpoint                            | Description                                    |
| ------ | ----------------------------------- | ---------------------------------------------- |
| POST   | `/sessions`                       | Create a new chat session                      |
| GET    | `/sessions`                       | Get all chat sessions                          |
| GET    | `/sessions/{session_id}/messages` | Retrieve chat history                          |
| DELETE | `/sessions/{session_id}`          | Delete a chat session                          |
| POST   | `/sessions/{session_id}/chat`     | Send a message and receive a streamed response |
| GET    | `/sessions/{session_id}/usage`    | Get token usage and estimated cost             |

All endpoints require the `x-api-key` header.

## Testing

Run all tests:

```bash
python -m pytest -v
```

Run tests with coverage:

```bash
python -m pytest --cov=app --cov-report=term-missing
```

The project achieved 82% test coverage.

Tests cover:

- API-key authentication
- Session isolation
- Rate limiting
- Mocked Gemini streaming
- Streaming and connection errors

## Features

- Multiple chat sessions
- Persistent conversation history
- Progressive AI response streaming
- Gemini API integration
- API-key authentication
- 20-message hourly rate limit
- Token usage tracking
- Estimated API cost reporting
- Error handling and retry mechanism
