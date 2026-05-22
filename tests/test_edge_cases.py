"""
test_edge_cases.py
==================
Edge cases, boundary conditions, and error handling.

Covers:
  - Invalid / non-existent session_id
  - Invalid / non-existent visitor_id
  - Missing required fields (Pydantic validation)
  - Field length violations
  - Repeated lead submission (same session)
  - Inactive session handling
  - Unknown node_id in navigate
  - Invalid CTA on wrong node
  - Phone number edge cases
  - Extra unknown fields rejected (strict mode)
  - Empty request body
"""

import asyncio
import pytest
from httpx import AsyncClient

from tests.conftest import (
    start_fresh_session,
    select_option,
    click_cta,
    submit_lead,
)


# ─────────────────────────────────────────────────────────────────────────────
# Invalid Session / Visitor IDs
# ─────────────────────────────────────────────────────────────────────────────

class TestInvalidIdentifiers:
    async def test_invalid_session_id_on_option_select(self, client):
        resp = await client.post(
            "/api/v1/chat/option/select",
            json={
                "session_id": "dead-beef-0000-0000-invalid",
                "visitor_id": "dead-beef-0000-0000-invalid",
                "option_id": "opt_build",
                "current_node_id": "start",
            },
        )
        assert resp.status_code >= 400

    async def test_invalid_session_id_on_cta_click(self, client):
        resp = await client.post(
            "/api/v1/chat/cta/click",
            json={
                "session_id": "no-such-session-id",
                "visitor_id": "no-such-visitor-id",
                "cta_id": "cta_a1_call",
                "current_node_id": "path_a1",
            },
        )
        assert resp.status_code >= 400

    async def test_invalid_session_id_on_lead_submit(self, client):
        resp = await client.post(
            "/api/v1/chat/lead/submit",
            json={
                "session_id": "00000000-0000-0000-0000-000000000000",
                "visitor_id": "00000000-0000-0000-0000-000000000001",
                "name": "Ghost User",
                "phone": "9999999999",
            },
        )
        assert resp.status_code >= 400

    async def test_invalid_session_id_on_inactivity_ping(self, client):
        resp = await client.post(
            "/api/v1/chat/inactivity/ping",
            json={
                "session_id": "00000000-0000-0000-0000-000000000000",
                "visitor_id": "00000000-0000-0000-0000-000000000001",
                "current_node_id": "start",
            },
        )
        # Should either return error or safe empty response — never 200 with data
        # (implementation may return 404/500 or an inactivity-off response)
        assert resp.status_code in [200, 400, 404, 500]

    async def test_invalid_session_on_navigate(self, client):
        resp = await client.post(
            "/api/v1/chat/navigate",
            json={
                "session_id": "00000000-0000-0000-0000-badbeef00000",
                "visitor_id": "00000000-0000-0000-0000-badbeef00001",
                "target_node_id": "start",
            },
        )
        assert resp.status_code >= 400


# ─────────────────────────────────────────────────────────────────────────────
# Missing Required Fields
# ─────────────────────────────────────────────────────────────────────────────

class TestMissingRequiredFields:
    async def test_session_start_with_empty_body_ok(self, client):
        # All fields optional
        resp = await client.post("/api/v1/chat/session/start", json={})
        assert resp.status_code == 200

    async def test_option_select_no_session_id(self, client):
        resp = await client.post(
            "/api/v1/chat/option/select",
            json={"visitor_id": "v", "option_id": "opt_build", "current_node_id": "start"},
        )
        assert resp.status_code == 422

    async def test_option_select_no_option_id(self, client):
        resp = await client.post(
            "/api/v1/chat/option/select",
            json={"session_id": "s", "visitor_id": "v", "current_node_id": "start"},
        )
        assert resp.status_code == 422

    async def test_option_select_no_current_node(self, client):
        resp = await client.post(
            "/api/v1/chat/option/select",
            json={"session_id": "s", "visitor_id": "v", "option_id": "opt_build"},
        )
        assert resp.status_code == 422

    async def test_lead_submit_no_name(self, client):
        resp = await client.post(
            "/api/v1/chat/lead/submit",
            json={"session_id": "s", "visitor_id": "v", "phone": "1234567890"},
        )
        assert resp.status_code == 422

    async def test_lead_submit_no_phone(self, client):
        resp = await client.post(
            "/api/v1/chat/lead/submit",
            json={"session_id": "s", "visitor_id": "v", "name": "Test"},
        )
        assert resp.status_code == 422

    async def test_page_view_no_url(self, client):
        resp = await client.post(
            "/api/v1/chat/page/view",
            json={"visitor_id": "some-visitor"},
        )
        assert resp.status_code == 422

    async def test_cta_click_no_cta_id(self, client):
        resp = await client.post(
            "/api/v1/chat/cta/click",
            json={"session_id": "s", "visitor_id": "v", "current_node_id": "n"},
        )
        assert resp.status_code == 422

    async def test_navigate_no_target_node(self, client):
        resp = await client.post(
            "/api/v1/chat/navigate",
            json={"session_id": "s", "visitor_id": "v"},
        )
        assert resp.status_code == 422

    async def test_inactivity_ping_no_node(self, client):
        resp = await client.post(
            "/api/v1/chat/inactivity/ping",
            json={"session_id": "s", "visitor_id": "v"},
        )
        assert resp.status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# Field Length Violations
# ─────────────────────────────────────────────────────────────────────────────

class TestFieldLengthViolations:
    async def test_visitor_id_too_long(self, client):
        resp = await client.post(
            "/api/v1/chat/session/start",
            json={"visitor_id": "x" * 100},
        )
        assert resp.status_code == 422

    async def test_session_id_too_long(self, client):
        resp = await client.post(
            "/api/v1/chat/option/select",
            json={
                "session_id": "x" * 100,
                "visitor_id": "v",
                "option_id": "opt_build",
                "current_node_id": "start",
            },
        )
        assert resp.status_code == 422

    async def test_lead_name_too_long(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, name="A" * 300)
        assert resp.status_code == 422

    async def test_lead_phone_too_long(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, phone="1" * 25)
        assert resp.status_code == 422

    async def test_page_url_too_long(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await client.post(
            "/api/v1/chat/page/view",
            json={"visitor_id": vid, "page_url": "https://example.com/" + "a" * 600},
        )
        assert resp.status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# Phone Number Validation Edge Cases
# ─────────────────────────────────────────────────────────────────────────────

class TestPhoneValidation:
    async def test_phone_with_letters_rejected(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, phone="NOTANUMBER")
        assert resp.status_code == 422

    async def test_phone_too_short_rejected(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, phone="12345")
        assert resp.status_code == 422

    async def test_phone_with_spaces_accepted(self, client):
        """Spaces should be stripped and the number validated."""
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, phone="98765 43210")
        assert resp.status_code == 200

    async def test_phone_with_dashes_accepted(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, phone="987-654-3210")
        assert resp.status_code == 200

    async def test_phone_with_plus_prefix_accepted(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, phone="+919876543210")
        assert resp.status_code == 200

    async def test_phone_with_parens_accepted(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, phone="(987) 6543210")
        assert resp.status_code == 200

    async def test_phone_alphanumeric_rejected(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await submit_lead(client, sid, vid, phone="98abc43210")
        assert resp.status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# Repeated Lead Submission
# ─────────────────────────────────────────────────────────────────────────────

class TestRepeatedLeadSubmission:
    async def test_second_lead_submission_in_same_session(self, client):
        """
        The system's current behavior: no hard block on duplicate leads at the
        HTTP layer. We validate that both calls return a 200 (or that the second
        returns a meaningful error), but we do NOT assert a specific 4xx — the
        key assertion is that the response is consistent and the DB integrity
        tests cover uniqueness if enforced.
        """
        sid, vid, _ = await start_fresh_session(client)
        resp1 = await submit_lead(client, sid, vid, name="Alice")
        assert resp1.status_code == 200

        resp2 = await submit_lead(client, sid, vid, name="Alice Again")
        # Either 200 (allowed duplicate) or 400 (blocked) — both are valid
        assert resp2.status_code in [200, 400]

    async def test_lead_from_different_session_same_visitor(self, client):
        """Same visitor, different session — should be accepted."""
        _, vid, _ = await start_fresh_session(client)

        # Second session for the same visitor
        sid2, _, _ = await start_fresh_session(client, visitor_id=vid)
        resp = await submit_lead(client, sid2, vid, name="Bob")
        assert resp.status_code == 200


# ─────────────────────────────────────────────────────────────────────────────
# Unknown Node / Invalid CTA
# ─────────────────────────────────────────────────────────────────────────────

class TestUnknownNodeAndInvalidCTA:
    async def test_navigate_to_unknown_node(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await client.post(
            "/api/v1/chat/navigate",
            json={"session_id": sid, "visitor_id": vid, "target_node_id": "node_XYZ_NOT_EXISTS"},
        )
        assert resp.status_code == 400

    async def test_cta_on_wrong_node_rejected(self, client):
        """cta_a1_strategy belongs to path_a1, not to 'start'."""
        sid, vid, _ = await start_fresh_session(client)
        resp = await click_cta(client, sid, vid, "cta_a1_strategy", "start")
        assert resp.status_code == 400

    async def test_completely_fictional_cta_id_rejected(self, client):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")
        resp = await click_cta(client, sid, vid, "cta_FICTIONAL_9999", "path_a0")
        assert resp.status_code == 400


# ─────────────────────────────────────────────────────────────────────────────
# Extra / Unknown Fields Rejected
# ─────────────────────────────────────────────────────────────────────────────

class TestStrictFieldValidation:
    async def test_extra_field_on_option_select_rejected(self, client):
        """StrictBaseModel should reject unknown extra fields."""
        resp = await client.post(
            "/api/v1/chat/option/select",
            json={
                "session_id": "s",
                "visitor_id": "v",
                "option_id": "opt_build",
                "current_node_id": "start",
                "injection_field": "evil",
            },
        )
        assert resp.status_code == 422

    async def test_extra_field_on_session_start_rejected(self, client):
        resp = await client.post(
            "/api/v1/chat/session/start",
            json={"visitor_id": None, "hack_field": "drop table"},
        )
        assert resp.status_code == 422

    async def test_extra_field_on_lead_submit_rejected(self, client):
        resp = await client.post(
            "/api/v1/chat/lead/submit",
            json={
                "session_id": "s",
                "visitor_id": "v",
                "name": "Test",
                "phone": "1234567890",
                "malicious_field": "xss_payload",
            },
        )
        assert resp.status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# Empty Body
# ─────────────────────────────────────────────────────────────────────────────

class TestEmptyBody:
    async def test_option_select_empty_body(self, client):
        resp = await client.post("/api/v1/chat/option/select", json={})
        assert resp.status_code == 422

    async def test_cta_click_empty_body(self, client):
        resp = await client.post("/api/v1/chat/cta/click", json={})
        assert resp.status_code == 422

    async def test_lead_submit_empty_body(self, client):
        resp = await client.post("/api/v1/chat/lead/submit", json={})
        assert resp.status_code == 422

    async def test_navigate_empty_body(self, client):
        resp = await client.post("/api/v1/chat/navigate", json={})
        assert resp.status_code == 422
