"""
test_api_integration.py
=======================
Integration tests for every HTTP endpoint exposed by the chatbot API.

Covers:
  - POST /api/v1/chat/session/start
  - POST /api/v1/chat/option/select
  - POST /api/v1/chat/cta/click
  - POST /api/v1/chat/lead/submit
  - POST /api/v1/chat/inactivity/ping
  - POST /api/v1/chat/page/view
  - POST /api/v1/chat/navigate
  - GET  /api/v1/health

Each test validates: status codes, response schema, field presence/types,
session persistence, visitor creation/reuse, and node transitions.
"""

import pytest
from httpx import AsyncClient

from tests.conftest import (
    start_fresh_session,
    select_option,
    click_cta,
    submit_lead,
)


# ─────────────────────────────────────────────────────────────────────────────
# Health check
# ─────────────────────────────────────────────────────────────────────────────

class TestHealthEndpoint:
    async def test_health_returns_200(self, client):
        resp = await client.get("/api/v1/health")
        assert resp.status_code == 200

    async def test_health_schema(self, client):
        data = (await client.get("/api/v1/health")).json()
        assert "status" in data
        assert "version" in data
        assert "timestamp" in data
        assert data["status"] == "ok"


# ─────────────────────────────────────────────────────────────────────────────
# POST /chat/session/start
# ─────────────────────────────────────────────────────────────────────────────

class TestSessionStart:
    async def test_new_session_returns_200(self, client):
        resp = await client.post("/api/v1/chat/session/start", json={})
        assert resp.status_code == 200

    async def test_new_session_response_schema(self, client):
        data = (await client.post("/api/v1/chat/session/start", json={})).json()
        assert "session_id" in data
        assert "visitor_id" in data
        assert "is_returning" in data
        assert "node" in data
        assert isinstance(data["session_id"], str)
        assert isinstance(data["visitor_id"], str)
        assert isinstance(data["is_returning"], bool)

    async def test_new_session_starts_at_start_node(self, client):
        data = (await client.post("/api/v1/chat/session/start", json={})).json()
        assert data["node"]["node_id"] == "start"

    async def test_start_node_has_options(self, client):
        data = (await client.post("/api/v1/chat/session/start", json={})).json()
        options = data["node"]["options"]
        assert isinstance(options, list)
        assert len(options) > 0
        for opt in options:
            assert "id" in opt
            assert "label" in opt

    async def test_new_visitor_is_not_returning(self, client):
        data = (await client.post("/api/v1/chat/session/start", json={})).json()
        assert data["is_returning"] is False

    async def test_returning_visitor_detected(self, client):
        # First visit
        first = (await client.post("/api/v1/chat/session/start", json={})).json()
        visitor_id = first["visitor_id"]

        # Second visit — same visitor_id
        second = (
            await client.post(
                "/api/v1/chat/session/start",
                json={"visitor_id": visitor_id},
            )
        ).json()
        assert second["is_returning"] is True

    async def test_returning_visitor_greeting_present(self, client):
        first = (await client.post("/api/v1/chat/session/start", json={})).json()
        second = (
            await client.post(
                "/api/v1/chat/session/start",
                json={"visitor_id": first["visitor_id"]},
            )
        ).json()
        # greeting may be None or a string
        assert "greeting" in second

    async def test_unknown_visitor_id_creates_new_visitor(self, client):
        data = (
            await client.post(
                "/api/v1/chat/session/start",
                json={"visitor_id": "00000000-0000-0000-0000-000000000000"},
            )
        ).json()
        assert "visitor_id" in data
        assert data["is_returning"] is False

    async def test_session_ids_unique_per_call(self, client):
        a = (await client.post("/api/v1/chat/session/start", json={})).json()
        b = (await client.post("/api/v1/chat/session/start", json={})).json()
        assert a["session_id"] != b["session_id"]

    async def test_with_page_url_accepted(self, client):
        resp = await client.post(
            "/api/v1/chat/session/start",
            json={"page_url": "https://example.com/home"},
        )
        assert resp.status_code == 200

    async def test_start_node_message_is_non_empty(self, client):
        data = (await client.post("/api/v1/chat/session/start", json={})).json()
        assert len(data["node"]["message"]) > 0


# ─────────────────────────────────────────────────────────────────────────────
# POST /chat/option/select
# ─────────────────────────────────────────────────────────────────────────────

class TestOptionSelect:
    async def test_valid_option_returns_200(self, client):
        sid, vid, node = await start_fresh_session(client)
        resp = await select_option(client, sid, vid, "opt_build", "start")
        assert resp.status_code == 200

    async def test_option_select_response_schema(self, client):
        sid, vid, node = await start_fresh_session(client)
        data = (
            await select_option(client, sid, vid, "opt_build", "start")
        ).json()
        assert "session_id" in data
        assert "node" in data
        assert data["session_id"] == sid

    async def test_option_transitions_to_correct_next_node(self, client):
        sid, vid, node = await start_fresh_session(client)
        data = (
            await select_option(client, sid, vid, "opt_build", "start")
        ).json()
        # opt_build → path_a0
        assert data["node"]["node_id"] == "path_a0"

    async def test_different_option_different_node(self, client):
        sid, vid, node = await start_fresh_session(client)
        data = (
            await select_option(client, sid, vid, "opt_revamp", "start")
        ).json()
        assert data["node"]["node_id"] == "path_b0"

    async def test_invalid_option_id_returns_400(self, client):
        sid, vid, node = await start_fresh_session(client)
        resp = await select_option(client, sid, vid, "opt_nonexistent_xyz", "start")
        assert resp.status_code == 400

    async def test_missing_session_id_returns_422(self, client):
        resp = await client.post(
            "/api/v1/chat/option/select",
            json={"visitor_id": "v", "option_id": "opt_build", "current_node_id": "start"},
        )
        assert resp.status_code == 422

    async def test_missing_visitor_id_returns_422(self, client):
        resp = await client.post(
            "/api/v1/chat/option/select",
            json={"session_id": "s", "option_id": "opt_build", "current_node_id": "start"},
        )
        assert resp.status_code == 422

    async def test_node_options_populated_in_response(self, client):
        sid, vid, _ = await start_fresh_session(client)
        data = (await select_option(client, sid, vid, "opt_build", "start")).json()
        # path_a0 should have options
        assert isinstance(data["node"]["options"], list)

    async def test_chained_option_selections(self, client):
        """Follow: start → path_a0 → path_a1."""
        sid, vid, _ = await start_fresh_session(client)
        # Step 1
        d1 = (await select_option(client, sid, vid, "opt_build", "start")).json()
        assert d1["node"]["node_id"] == "path_a0"
        # Step 2 — pick first option from path_a0
        first_opt = d1["node"]["options"][0]
        d2 = (
            await select_option(
                client, sid, vid, first_opt["id"], "path_a0"
            )
        ).json()
        assert d2["node"]["node_id"] == first_opt["next"]

    async def test_faq_option_transitions_to_faq_menu(self, client):
        sid, vid, _ = await start_fresh_session(client)
        data = (await select_option(client, sid, vid, "opt_faq", "start")).json()
        assert data["node"]["node_id"] == "faq_menu"


# ─────────────────────────────────────────────────────────────────────────────
# POST /chat/cta/click
# ─────────────────────────────────────────────────────────────────────────────

class TestCTAClick:
    async def _reach_path_a1(self, client):
        sid, vid, _ = await start_fresh_session(client)
        # opt_build → path_a0; pick first option to reach path_a1
        d = (await select_option(client, sid, vid, "opt_build", "start")).json()
        first_opt = d["node"]["options"][0]
        d2 = (await select_option(client, sid, vid, first_opt["id"], "path_a0")).json()
        return sid, vid, d2["node"]

    async def test_cta_click_returns_200(self, client):
        sid, vid, node = await self._reach_path_a1(client)
        cta = node["ctas"][0]
        resp = await click_cta(client, sid, vid, cta["id"], node["node_id"])
        assert resp.status_code == 200

    async def test_cta_response_schema(self, client):
        sid, vid, node = await self._reach_path_a1(client)
        cta = node["ctas"][0]
        data = (await click_cta(client, sid, vid, cta["id"], node["node_id"])).json()
        assert "session_id" in data
        assert "cta_id" in data
        assert "link" in data
        assert "trigger_lead" in data

    async def test_non_lead_cta_trigger_lead_false(self, client):
        sid, vid, node = await self._reach_path_a1(client)
        # Find a CTA that does NOT trigger lead
        non_lead_cta = next(
            (c for c in node["ctas"] if not c.get("trigger_lead", False)),
            None,
        )
        if non_lead_cta is None:
            pytest.skip("No non-lead CTAs on this node")
        data = (
            await click_cta(client, sid, vid, non_lead_cta["id"], node["node_id"])
        ).json()
        assert data["trigger_lead"] is False

    async def test_lead_trigger_cta_returns_trigger_lead_true(self, client):
        sid, vid, node = await self._reach_path_a1(client)
        lead_cta = next(
            (c for c in node["ctas"] if c.get("trigger_lead", False)),
            None,
        )
        if lead_cta is None:
            pytest.skip("No lead-trigger CTAs on this node")
        data = (
            await click_cta(client, sid, vid, lead_cta["id"], node["node_id"])
        ).json()
        assert data["trigger_lead"] is True

    async def test_invalid_cta_id_returns_400(self, client):
        sid, vid, node = await self._reach_path_a1(client)
        resp = await click_cta(client, sid, vid, "cta_nonexistent_abc", node["node_id"])
        assert resp.status_code == 400

    async def test_missing_session_id_returns_422(self, client):
        resp = await client.post(
            "/api/v1/chat/cta/click",
            json={"visitor_id": "v", "cta_id": "c", "current_node_id": "n"},
        )
        assert resp.status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# POST /chat/lead/submit
# ─────────────────────────────────────────────────────────────────────────────

class TestLeadSubmit:
    async def test_lead_submit_returns_200(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid)
        assert resp.status_code == 200

    async def test_lead_submit_response_schema(self, client):
        sid, vid, _ = await start_fresh_session(client)
        data = (await submit_lead(client, sid, vid)).json()
        assert "success" in data
        assert "lead_id" in data
        assert "node" in data
        assert data["success"] is True
        assert isinstance(data["lead_id"], str)

    async def test_lead_submit_returns_confirmation_node(self, client):
        sid, vid, _ = await start_fresh_session(client)
        data = (await submit_lead(client, sid, vid)).json()
        assert data["node"]["node_id"] == "lead_submitted"

    async def test_invalid_phone_returns_422(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, phone="abc-invalid")
        assert resp.status_code == 422

    async def test_short_phone_returns_422(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, phone="123")
        assert resp.status_code == 422

    async def test_empty_name_returns_422(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, name="")
        assert resp.status_code == 422

    async def test_lead_without_description_accepted(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, description=None)
        assert resp.status_code == 200

    async def test_lead_with_trigger_node_accepted(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, trigger_node="path_a1")
        assert resp.status_code == 200

    async def test_missing_session_id_returns_422(self, client):
        resp = await client.post(
            "/api/v1/chat/lead/submit",
            json={"visitor_id": "v", "name": "X", "phone": "1234567"},
        )
        assert resp.status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# POST /chat/inactivity/ping
# ─────────────────────────────────────────────────────────────────────────────

class TestInactivityPing:
    async def test_inactivity_ping_returns_200(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await client.post(
            "/api/v1/chat/inactivity/ping",
            json={"session_id": sid, "visitor_id": vid, "current_node_id": "start"},
        )
        assert resp.status_code == 200

    async def test_inactivity_response_schema(self, client):
        sid, vid, _ = await start_fresh_session(client)
        data = (
            await client.post(
                "/api/v1/chat/inactivity/ping",
                json={"session_id": sid, "visitor_id": vid, "current_node_id": "start"},
            )
        ).json()
        assert "prompt" in data
        assert "should_show" in data
        assert isinstance(data["should_show"], bool)

    async def test_fresh_session_no_inactivity(self, client):
        """Right after session start, inactivity should not trigger."""
        sid, vid, _ = await start_fresh_session(client)
        data = (
            await client.post(
                "/api/v1/chat/inactivity/ping",
                json={"session_id": sid, "visitor_id": vid, "current_node_id": "start"},
            )
        ).json()
        # A brand-new session should NOT be inactive
        assert data["should_show"] is False

    async def test_missing_fields_returns_422(self, client):
        resp = await client.post(
            "/api/v1/chat/inactivity/ping",
            json={"session_id": "s"},
        )
        assert resp.status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# POST /chat/page/view
# ─────────────────────────────────────────────────────────────────────────────

class TestPageView:
    async def test_page_view_returns_200(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await client.post(
            "/api/v1/chat/page/view",
            json={"visitor_id": vid, "session_id": sid, "page_url": "https://orus.studio/services"},
        )
        assert resp.status_code == 200

    async def test_page_view_response_schema(self, client):
        sid, vid, _ = await start_fresh_session(client)
        data = (
            await client.post(
                "/api/v1/chat/page/view",
                json={"visitor_id": vid, "page_url": "https://orus.studio/services"},
            )
        ).json()
        assert "acknowledged" in data
        assert data["acknowledged"] is True

    async def test_page_view_with_slug(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await client.post(
            "/api/v1/chat/page/view",
            json={
                "visitor_id": vid,
                "page_url": "https://orus.studio/services/mobile",
                "page_slug": "mobile",
            },
        )
        assert resp.status_code == 200

    async def test_page_view_without_session_accepted(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await client.post(
            "/api/v1/chat/page/view",
            json={"visitor_id": vid, "page_url": "https://orus.studio/about"},
        )
        assert resp.status_code == 200

    async def test_missing_visitor_id_returns_422(self, client):
        resp = await client.post(
            "/api/v1/chat/page/view",
            json={"page_url": "https://example.com"},
        )
        assert resp.status_code == 422

    async def test_missing_page_url_returns_422(self, client):
        resp = await client.post(
            "/api/v1/chat/page/view",
            json={"visitor_id": "some-visitor"},
        )
        assert resp.status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# POST /chat/navigate
# ─────────────────────────────────────────────────────────────────────────────

class TestNavigate:
    async def test_navigate_to_faq_menu_returns_200(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await client.post(
            "/api/v1/chat/navigate",
            json={"session_id": sid, "visitor_id": vid, "target_node_id": "faq_menu"},
        )
        assert resp.status_code == 200

    async def test_navigate_response_schema(self, client):
        sid, vid, _ = await start_fresh_session(client)
        data = (
            await client.post(
                "/api/v1/chat/navigate",
                json={"session_id": sid, "visitor_id": vid, "target_node_id": "faq_menu"},
            )
        ).json()
        assert "node_id" in data
        assert "message" in data
        assert data["node_id"] == "faq_menu"

    async def test_navigate_to_start_returns_start_node(self, client):
        sid, vid, _ = await start_fresh_session(client)
        data = (
            await client.post(
                "/api/v1/chat/navigate",
                json={"session_id": sid, "visitor_id": vid, "target_node_id": "start"},
            )
        ).json()
        assert data["node_id"] == "start"

    async def test_navigate_unknown_node_returns_400(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await client.post(
            "/api/v1/chat/navigate",
            json={"session_id": sid, "visitor_id": vid, "target_node_id": "ghost_node_xyz"},
        )
        assert resp.status_code == 400

    async def test_navigate_missing_fields_returns_422(self, client):
        resp = await client.post(
            "/api/v1/chat/navigate",
            json={"session_id": "s"},
        )
        assert resp.status_code == 422
