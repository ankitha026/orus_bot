"""
conftest.py — Shared pytest fixtures for the Orus Chatbot test suite.

Provides:
  - In-memory async SQLite database (fresh per test)
  - Async test client wired to the FastAPI app
  - Pre-initialized flow loader (singleton reset between tests)
  - Convenience helpers: start_session, make_visitor
"""

import os
import asyncio
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# ── Force test environment before any app imports ──────────────────────────
os.environ.setdefault("SECRET_KEY", "test-super-secret-key-for-pytest-only")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("ENVIRONMENT", "testing")
os.environ.setdefault("DEBUG", "False")
os.environ.setdefault("ANALYTICS_ENABLED", "True")
os.environ.setdefault("INACTIVITY_TIMEOUT_SECONDS", "5")
os.environ.setdefault("FLOW_CONFIG_PATH", "data/conversation_flow.json")
os.environ.setdefault("TRUST_SIGNALS_PATH", "data/trust_signals.json")

# ── App imports (after env is set) ─────────────────────────────────────────
from app.db.database import Base, get_db
from app.flows import flow_loader as flow_loader_module
from app.flows.flow_loader import FlowLoader, init_flow_loader
from app.main import app

# ── Test DB URL (isolated in-memory per session) ───────────────────────────
TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


# ─────────────────────────────────────────────────────────────────────────────
# Event loop — module-scoped so async fixtures can share one loop
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def event_loop_policy():
    return asyncio.DefaultEventLoopPolicy()


# ─────────────────────────────────────────────────────────────────────────────
# Database fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture(scope="function")
async def test_engine():
    """
    Create a fresh in-memory SQLite engine per test function.
    Tables are created and dropped around each test.
    """
    engine = create_async_engine(
        TEST_DB_URL,
        echo=False,
        
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def test_session_factory(test_engine):
    """Return an async_sessionmaker bound to the test engine."""
    return async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


@pytest_asyncio.fixture(scope="function")
async def db_session(test_session_factory) -> AsyncGenerator[AsyncSession, None]:
    """
    Provide a raw AsyncSession for direct DB assertions.
    Each test gets its own session; changes are committed so that
    assertions using a second session can see them.
    """
    async with test_session_factory() as session:
        yield session


# ─────────────────────────────────────────────────────────────────────────────
# Flow loader fixture
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session", autouse=True)
def initialize_flow_loader():
    """
    Initialize the global FlowLoader singleton once per test session.
    Points at the real JSON files in data/.
    """
    init_flow_loader(
        flow_path="data/conversation_flow.json",
        trust_path="data/trust_signals.json",
    )
    yield
    # Reset singleton so other test sessions start clean
    flow_loader_module._flow_loader = None


# ─────────────────────────────────────────────────────────────────────────────
# HTTP client fixture
# ─────────────────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture(scope="function")
async def client(test_session_factory) -> AsyncGenerator[AsyncClient, None]:
    """
    Async HTTP client wired to the FastAPI app.

    The app's `get_db` dependency is overridden so every request uses the
    same isolated in-memory database as the test.
    """

    async def override_get_db():
        async with test_session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        yield ac

    app.dependency_overrides.clear()


# ─────────────────────────────────────────────────────────────────────────────
# Convenience helpers (not fixtures — plain async functions)
# ─────────────────────────────────────────────────────────────────────────────

async def start_fresh_session(client: AsyncClient, visitor_id: str | None = None):
    """Start a session and return (session_id, visitor_id, node_response)."""
    payload: dict = {}
    if visitor_id:
        payload["visitor_id"] = visitor_id

    resp = await client.post("/api/v1/chat/session/start", json=payload)
    assert resp.status_code == 200, f"session/start failed: {resp.text}"
    data = resp.json()
    return data["session_id"], data["visitor_id"], data["node"]


async def select_option(
    client: AsyncClient,
    session_id: str,
    visitor_id: str,
    option_id: str,
    current_node_id: str,
):
    """POST /chat/option/select and return response JSON."""
    resp = await client.post(
        "/api/v1/chat/option/select",
        json={
            "session_id": session_id,
            "visitor_id": visitor_id,
            "option_id": option_id,
            "current_node_id": current_node_id,
        },
    )
    return resp


async def click_cta(
    client: AsyncClient,
    session_id: str,
    visitor_id: str,
    cta_id: str,
    current_node_id: str,
):
    """POST /chat/cta/click and return response."""
    resp = await client.post(
        "/api/v1/chat/cta/click",
        json={
            "session_id": session_id,
            "visitor_id": visitor_id,
            "cta_id": cta_id,
            "current_node_id": current_node_id,
        },
    )
    return resp


async def submit_lead(
    client: AsyncClient,
    session_id: str,
    visitor_id: str,
    name: str = "Test User",
    phone: str = "9876543210",
    description: str | None = "Test description",
    trigger_node: str | None = "lead_capture",
    trigger_cta: str | None = None,
):
    """POST /chat/lead/submit and return response."""
    resp = await client.post(
        "/api/v1/chat/lead/submit",
        json={
            "session_id": session_id,
            "visitor_id": visitor_id,
            "name": name,
            "phone": phone,
            "description": description,
            "trigger_node": trigger_node,
            "trigger_cta": trigger_cta,
        },
    )
    return resp
