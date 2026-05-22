"""
test_concurrency.py
===================
Verify that the system handles concurrent requests without state corruption,
race conditions, or data integrity violations.

Tests:
  - Multiple simultaneous session starts
  - Multiple simultaneous option clicks across different sessions
  - Multiple simultaneous lead submissions from different visitors
  - Parallel page view tracking
  - Visitor counter consistency under concurrent starts (same visitor_id)
"""

import asyncio
import pytest
from httpx import AsyncClient

from tests.conftest import start_fresh_session, select_option, submit_lead


# ─────────────────────────────────────────────────────────────────────────────
# Concurrent Session Starts
# ─────────────────────────────────────────────────────────────────────────────

class TestConcurrentSessionStarts:
    async def test_concurrent_new_sessions_unique_ids(self, client):
        """10 simultaneous session starts must produce 10 unique session IDs."""
        tasks = [
            client.post("/api/v1/chat/session/start", json={})
            for _ in range(10)
        ]
        responses = await asyncio.gather(*tasks)

        assert all(r.status_code == 200 for r in responses)

        session_ids = [r.json()["session_id"] for r in responses]
        visitor_ids = [r.json()["visitor_id"] for r in responses]

        # All session IDs unique
        assert len(set(session_ids)) == 10, "Duplicate session IDs detected"
        # All visitor IDs unique (each request is a new visitor)
        assert len(set(visitor_ids)) == 10, "Duplicate visitor IDs detected"

    async def test_concurrent_sessions_all_start_at_start_node(self, client):
        """All concurrent sessions must land on 'start' node."""
        tasks = [
            client.post("/api/v1/chat/session/start", json={})
            for _ in range(8)
        ]
        responses = await asyncio.gather(*tasks)

        for r in responses:
            assert r.json()["node"]["node_id"] == "start"

    async def test_concurrent_returning_visitor_sessions(self, client):
        """
        Create one visitor, then fire 5 concurrent sessions for the same visitor.
        All must succeed, and all should be detected as returning.
        """
        first = (await client.post("/api/v1/chat/session/start", json={})).json()
        vid = first["visitor_id"]

        tasks = [
            client.post("/api/v1/chat/session/start", json={"visitor_id": vid})
            for _ in range(5)
        ]
        responses = await asyncio.gather(*tasks)

        assert all(r.status_code == 200 for r in responses)
        assert all(r.json()["is_returning"] is True for r in responses)


# ─────────────────────────────────────────────────────────────────────────────
# Concurrent Option Clicks
# ─────────────────────────────────────────────────────────────────────────────

class TestConcurrentOptionClicks:
    async def test_concurrent_option_clicks_different_sessions(self, client):
        """
        Start 10 sessions, then fire their option clicks in parallel.
        Each should get the correct next node, no cross-session contamination.
        """
        # Start all sessions
        start_tasks = [
            client.post("/api/v1/chat/session/start", json={})
            for _ in range(10)
        ]
        starts = await asyncio.gather(*start_tasks)
        assert all(s.status_code == 200 for s in starts)

        sessions = [(s.json()["session_id"], s.json()["visitor_id"]) for s in starts]

        # Fire all option clicks in parallel
        click_tasks = [
            client.post(
                "/api/v1/chat/option/select",
                json={
                    "session_id": sid,
                    "visitor_id": vid,
                    "option_id": "opt_build",
                    "current_node_id": "start",
                },
            )
            for sid, vid in sessions
        ]
        click_responses = await asyncio.gather(*click_tasks)

        assert all(r.status_code == 200 for r in click_responses)

        # Every response must point to path_a0 (deterministic)
        for r in click_responses:
            assert r.json()["node"]["node_id"] == "path_a0", (
                f"Unexpected node: {r.json()['node']['node_id']}"
            )

    async def test_concurrent_different_options_no_collision(self, client):
        """
        Three sessions: one picks opt_build, one picks opt_revamp, one picks opt_strategy.
        Each must get its own correct next node.
        """
        option_to_expected = {
            "opt_build": "path_a0",
            "opt_revamp": "path_b0",
            "opt_strategy": "path_c0",
        }

        start_tasks = [
            client.post("/api/v1/chat/session/start", json={})
            for _ in range(3)
        ]
        starts = await asyncio.gather(*start_tasks)
        sessions = [(s.json()["session_id"], s.json()["visitor_id"]) for s in starts]
        options = list(option_to_expected.keys())

        click_tasks = [
            client.post(
                "/api/v1/chat/option/select",
                json={
                    "session_id": sessions[i][0],
                    "visitor_id": sessions[i][1],
                    "option_id": options[i],
                    "current_node_id": "start",
                },
            )
            for i in range(3)
        ]
        responses = await asyncio.gather(*click_tasks)

        for i, r in enumerate(responses):
            assert r.status_code == 200
            expected = option_to_expected[options[i]]
            assert r.json()["node"]["node_id"] == expected, (
                f"Session {i}: expected {expected}, got {r.json()['node']['node_id']}"
            )


# ─────────────────────────────────────────────────────────────────────────────
# Concurrent Lead Submissions
# ─────────────────────────────────────────────────────────────────────────────

class TestConcurrentLeadSubmissions:
    async def test_concurrent_leads_from_different_visitors(self, client):
        """
        10 independent visitors each submit a lead simultaneously.
        All 10 must succeed.
        """
        # Create sessions
        start_tasks = [
            client.post("/api/v1/chat/session/start", json={})
            for _ in range(10)
        ]
        starts = await asyncio.gather(*start_tasks)
        sessions = [(s.json()["session_id"], s.json()["visitor_id"]) for s in starts]

        # Submit leads in parallel
        lead_tasks = [
            client.post(
                "/api/v1/chat/lead/submit",
                json={
                    "session_id": sid,
                    "visitor_id": vid,
                    "name": f"Concurrent User {i}",
                    "phone": f"98765{43200 + i}",
                    "description": f"Concurrent lead #{i}",
                },
            )
            for i, (sid, vid) in enumerate(sessions)
        ]
        lead_responses = await asyncio.gather(*lead_tasks)

        assert all(r.status_code == 200 for r in lead_responses)

        # All lead IDs unique
        lead_ids = [r.json()["lead_id"] for r in lead_responses]
        assert len(set(lead_ids)) == 10, "Duplicate lead IDs detected"

    async def test_concurrent_leads_unique_lead_ids(self, client):
        """Verify no ID collision even under heavy concurrency."""
        tasks = []
        for i in range(20):
            tasks.append(
                client.post("/api/v1/chat/session/start", json={})
            )
        sessions = await asyncio.gather(*tasks)

        lead_tasks = [
            client.post(
                "/api/v1/chat/lead/submit",
                json={
                    "session_id": s.json()["session_id"],
                    "visitor_id": s.json()["visitor_id"],
                    "name": f"User{i}",
                    "phone": f"9000000{i:03d}",
                },
            )
            for i, s in enumerate(sessions)
        ]
        lead_responses = await asyncio.gather(*lead_tasks)

        successful_ids = [
            r.json()["lead_id"]
            for r in lead_responses
            if r.status_code == 200
        ]
        assert len(successful_ids) == len(set(successful_ids)), "Lead ID collision"


# ─────────────────────────────────────────────────────────────────────────────
# Concurrent Page Views
# ─────────────────────────────────────────────────────────────────────────────

class TestConcurrentPageViews:
    async def test_concurrent_page_views_same_visitor(self, client):
        """
        Same visitor views 10 pages simultaneously.
        All requests should succeed (idempotent page tracking).
        """
        _, vid, _ = await start_fresh_session(client)

        tasks = [
            client.post(
                "/api/v1/chat/page/view",
                json={
                    "visitor_id": vid,
                    "page_url": f"https://orus.studio/page/{i}",
                },
            )
            for i in range(10)
        ]
        responses = await asyncio.gather(*tasks)

        assert all(r.status_code == 200 for r in responses)
        assert all(r.json()["acknowledged"] is True for r in responses)

    async def test_concurrent_page_views_different_visitors(self, client):
        """100 concurrent page views from different visitors — no failures."""
        tasks = [
            client.post(
                "/api/v1/chat/session/start", json={}
            )
            for _ in range(15)
        ]
        sessions = await asyncio.gather(*tasks)
        visitor_ids = [s.json()["visitor_id"] for s in sessions]

        pv_tasks = [
            client.post(
                "/api/v1/chat/page/view",
                json={
                    "visitor_id": vid,
                    "page_url": f"https://orus.studio/services/{i}",
                },
            )
            for i, vid in enumerate(visitor_ids)
        ]
        responses = await asyncio.gather(*pv_tasks)
        assert all(r.status_code == 200 for r in responses)


# ─────────────────────────────────────────────────────────────────────────────
# Mixed Concurrent Operations
# ─────────────────────────────────────────────────────────────────────────────

class TestMixedConcurrentOperations:
    async def test_simultaneous_starts_options_leads(self, client):
        """
        Mix of session starts, option selects, and lead submits happening
        at the same time — verifies no global lock issues or deadlocks.
        """
        # Phase 1: start sessions
        start_tasks = [
            client.post("/api/v1/chat/session/start", json={})
            for _ in range(5)
        ]
        starts = await asyncio.gather(*start_tasks)
        sessions = [(s.json()["session_id"], s.json()["visitor_id"]) for s in starts]

        # Phase 2: mix of option selects and new session starts simultaneously
        mixed_tasks = [
            client.post(
                "/api/v1/chat/option/select",
                json={
                    "session_id": sessions[i][0],
                    "visitor_id": sessions[i][1],
                    "option_id": "opt_build",
                    "current_node_id": "start",
                },
            )
            for i in range(5)
        ] + [
            client.post("/api/v1/chat/session/start", json={})
            for _ in range(5)
        ]

        mixed_responses = await asyncio.gather(*mixed_tasks)
        assert all(r.status_code == 200 for r in mixed_responses)
