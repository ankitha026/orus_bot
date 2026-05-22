# Orus Studio Chatbot

A deterministic, node-based chatbot backend for structured lead generation and visitor qualification. Built with FastAPI and SQLAlchemy async — no LLM, fully predictable conversation flows driven by JSON config.

---

## Tech Stack

- **FastAPI** 0.111 — async REST API
- **SQLAlchemy** 2.0 — async ORM
- **Alembic** — database migrations
- **PostgreSQL** + asyncpg — production database
- **Pydantic v2** — request/response validation
- **uvicorn** — ASGI server

---

## Features

- Node-based conversation engine driven by a JSON flow file
- Session and visitor state persistence with returning visitor recognition
- Universal lead capture with phone number validation
- Trust signal injection at configurable exchange thresholds
- Inactivity detection with contextual recovery prompts
- Service-aware re-engagement based on page tracking
- Full analytics — node visits, option clicks, CTAs, drop-offs, conversions

---

## Project Structure

```
orus-chatbot/
├── app/
│   ├── api/v1/
│   │   ├── chat.py           # Conversation endpoints
│   │   ├── analytics.py      # Analytics summary endpoint
│   │   └── health.py         # Health check
│   ├── core/
│   │   ├── config.py         # Settings (pydantic-settings)
│   │   └── logging.py        # Logging setup
│   ├── db/
│   │   └── database.py       # Engine, session factory, get_db
│   ├── flows/
│   │   ├── conversation_engine.py   # Node traversal logic
│   │   └── flow_loader.py           # JSON flow file loader
│   ├── models/
│   │   └── models.py         # SQLAlchemy ORM models
│   ├── schemas/
│   │   └── schemas.py        # Pydantic request/response schemas
│   ├── services/
│   │   ├── chatbot_service.py
│   │   ├── session_service.py
│   │   ├── lead_service.py
│   │   └── analytics_service.py
│   └── main.py               # App factory, lifespan, middleware
├── data/
│   ├── conversation_flow.json
│   └── trust_signals.json
├── migrations/               # Alembic migration files
├── tests/
├── .env.example
├── alembic.ini
└── requirements.txt
```

---

## Getting Started

### Prerequisites

- Python 3.10+
- PostgreSQL 14+

### 1. Clone and install

```bash
git clone https://github.com/your-org/orus-chatbot.git
cd orus-chatbot

python -m venv .venv
source .venv/bin/activate        # Linux/macOS
# .venv\Scripts\activate         # Windows

pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env`:

```dotenv
ENVIRONMENT=development
DATABASE_URL=postgresql+asyncpg://orus_user:your_password@localhost:5432/orus_chatbot
SECRET_KEY=your-secret-key-here   # generate: openssl rand -hex 32
```

### 3. Set up PostgreSQL

```sql
CREATE USER orus_user WITH PASSWORD 'your_password';
CREATE DATABASE orus_chatbot OWNER orus_user;
GRANT ALL PRIVILEGES ON DATABASE orus_chatbot TO orus_user;
\c orus_chatbot
GRANT ALL ON SCHEMA public TO orus_user;
```

### 4. Run database migrations

```bash
alembic upgrade head
```

### 5. Start the server

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

API docs available at `http://localhost:8000/docs`


## API Reference

All endpoints are prefixed with `/api/v1`.

### Health

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Returns app status and version |

---

### Chat

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/chat/session/start` | Start or restore a chat session |
| `POST` | `/chat/option/select` | Navigate the conversation tree |
| `POST` | `/chat/cta/click` | Handle a CTA button click |
| `POST` | `/chat/lead/submit` | Submit the lead capture form |
| `POST` | `/chat/inactivity/ping` | Check inactivity and get a recovery prompt |
| `POST` | `/chat/page/view` | Track a page view and get a context prompt |
| `POST` | `/chat/navigate` | Jump directly to a named conversation node |

**Typical conversation flow:**

```
POST /chat/session/start   →  get session_id + visitor_id + first node
POST /chat/option/select   →  navigate to next node (repeat as needed)
POST /chat/cta/click       →  handle a CTA (may trigger lead form)
POST /chat/lead/submit     →  capture lead data
```

**Example — start a session:**

```bash
curl -X POST http://localhost:8000/api/v1/chat/session/start \
  -H "Content-Type: application/json" \
  -d '{"page_url": "/services"}'
```

```json
{
  "session_id": "f3c1a2b4-...",
  "visitor_id": "9e8d7c6b-...",
  "is_returning": false,
  "node": {
    "node_id": "start",
    "message": "Hi! How can I help you today?",
    "options": [
      { "id": "explore_services", "label": "Explore services", "next": "services" },
      { "id": "get_quote", "label": "Get a quote", "next": "quote_path" }
    ],
    "ctas": [],
    "show_lead_form": false,
    "trust_signal": null
  }
}
```

---

### Analytics

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/analytics/summary` | Returns sessions, visitors, leads, conversion rate, top paths and services |

---

## Database Schema

| Table | Description |
|-------|-------------|
| `visitors` | Unique visitors identified by cookie. Tracks visit count, last path, lead status. |
| `sessions` | Individual chat sessions. Stores conversation history, current node, selected services. |
| `leads` | Submitted lead forms with name, phone, service context. |
| `analytics_events` | Individual tracking events (node visits, option clicks, CTAs, drop-offs). |

---

## Running Tests

Tests use an in-memory SQLite database — no PostgreSQL required.

```bash
pytest tests/ -v
```

```bash
# Run a specific test file
pytest tests/test_api_integration.py -v

# Run with coverage
pytest tests/ --cov=app --cov-report=term-missing
```

---

## Migrations

```bash
# Apply all pending migrations
alembic upgrade head

# Check current migration version
alembic current

# Generate a new migration after model changes
alembic revision --autogenerate -m "describe_your_change"

# Roll back one migration
alembic downgrade -1

# View migration history
alembic history --verbose
```

> **Note:** In `ENVIRONMENT=production`, the app does not call `create_all()` at startup. Alembic is the sole owner of schema changes. Always run `alembic upgrade head` before deploying a new version.

