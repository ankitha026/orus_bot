"""
test_conversation_flow.py
=========================
Simulate real user journeys through the conversation graph.

Tests:
  - Start → option chain → lead submit
  - Start → CTA click → lead form trigger
  - All three primary paths (A / B / C)
  - FAQ navigation
  - Invalid option handling
  - Invalid node transitions
  - Fallback error node behavior
  - Determinism: same inputs always produce same node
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
# Full Journey: Path A — Build a Product → Lead Submit
# ─────────────────────────────────────────────────────────────────────────────

class TestJourneyPathA:
    """
    Path A: build product → mobile → lead capture → submit
    opt_build → path_a0 → (first option) → path_a1 or deeper
    """

    async def _follow_path_a0(self, client):
        sid, vid, _ = await start_fresh_session(client)
        d = (await select_option(client, sid, vid, "opt_build", "start")).json()
        assert d["node"]["node_id"] == "path_a0"
        return sid, vid, d["node"]

    async def test_path_a_start_to_a0(self, client):
        _, _, node = await self._follow_path_a0(client)
        assert node["node_id"] == "path_a0"
        assert len(node["options"]) > 0

    async def test_path_a0_to_a1_via_first_option(self, client):
        sid, vid, node_a0 = await self._follow_path_a0(client)
        first_opt = node_a0["options"][0]
        d = (await select_option(client, sid, vid, first_opt["id"], "path_a0")).json()
        # Should land on path_a1 (mobile app)
        assert d["node"]["node_id"] == first_opt["next"]

    async def test_full_journey_to_lead_submit(self, client):
        """start → path_a0 → path_a1 → CTA lead trigger → lead_capture → submit"""
        sid, vid, _ = await start_fresh_session(client)

        # Step 1: Select "build product"
        d1 = (await select_option(client, sid, vid, "opt_build", "start")).json()
        node_a0 = d1["node"]

        # Step 2: Select first option from path_a0
        opt = node_a0["options"][0]
        d2 = (await select_option(client, sid, vid, opt["id"], "path_a0")).json()
        next_node = d2["node"]

        # Step 3: Find and click a lead-trigger CTA
        lead_ctas = [c for c in next_node.get("ctas", []) if c.get("trigger_lead")]
        if not lead_ctas:
            # Navigate deeper or use lead_capture directly
            lead_resp = await submit_lead(client, sid, vid, trigger_node=next_node["node_id"])
        else:
            cta = lead_ctas[0]
            cta_resp = (await click_cta(client, sid, vid, cta["id"], next_node["node_id"])).json()
            assert cta_resp["trigger_lead"] is True
            lead_resp = await submit_lead(
                client, sid, vid, trigger_node=next_node["node_id"], trigger_cta=cta["id"]
            )

        data = lead_resp.json()
        assert data["success"] is True
        assert data["node"]["node_id"] == "lead_submitted"

    async def test_path_a_all_options_are_valid(self, client):
        """Every option from path_a0 should successfully resolve a next node."""
        sid, vid, _ = await start_fresh_session(client)
        d = (await select_option(client, sid, vid, "opt_build", "start")).json()
        options = d["node"]["options"]

        for opt in options:
            s2, v2, _ = await start_fresh_session(client)
            # Navigate to path_a0
            await select_option(client, s2, v2, "opt_build", "start")
            resp = await select_option(client, s2, v2, opt["id"], "path_a0")
            assert resp.status_code == 200, f"Option {opt['id']} failed"
            node = resp.json()["node"]
            assert node["node_id"] == opt["next"]


# ─────────────────────────────────────────────────────────────────────────────
# Full Journey: Path B — Revamp
# ─────────────────────────────────────────────────────────────────────────────

class TestJourneyPathB:
    async def test_opt_revamp_reaches_path_b0(self, client):
        sid, vid, _ = await start_fresh_session(client)
        d = (await select_option(client, sid, vid, "opt_revamp", "start")).json()
        assert d["node"]["node_id"] == "path_b0"

    async def test_path_b_has_options(self, client):
        sid, vid, _ = await start_fresh_session(client)
        d = (await select_option(client, sid, vid, "opt_revamp", "start")).json()
        assert len(d["node"]["options"]) > 0

    async def test_path_b_option_resolves_correctly(self, client):
        sid, vid, _ = await start_fresh_session(client)
        d0 = (await select_option(client, sid, vid, "opt_revamp", "start")).json()
        opt = d0["node"]["options"][0]
        d1 = (await select_option(client, sid, vid, opt["id"], "path_b0")).json()
        assert d1["node"]["node_id"] == opt["next"]

    async def test_path_b_lead_submit(self, client):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_revamp", "start")
        resp = await submit_lead(client, sid, vid, trigger_node="path_b0")
        assert resp.json()["success"] is True


# ─────────────────────────────────────────────────────────────────────────────
# Full Journey: Path C — Strategy
# ─────────────────────────────────────────────────────────────────────────────

class TestJourneyPathC:
    async def test_opt_strategy_reaches_path_c0(self, client):
        sid, vid, _ = await start_fresh_session(client)
        d = (await select_option(client, sid, vid, "opt_strategy", "start")).json()
        assert d["node"]["node_id"] == "path_c0"

    async def test_path_c_options_valid(self, client):
        sid, vid, _ = await start_fresh_session(client)
        d0 = (await select_option(client, sid, vid, "opt_strategy", "start")).json()
        options = d0["node"]["options"]
        assert len(options) > 0
        for opt in options:
            assert "id" in opt and "label" in opt


# ─────────────────────────────────────────────────────────────────────────────
# FAQ Flow
# ─────────────────────────────────────────────────────────────────────────────

class TestFAQFlow:
    async def test_opt_faq_reaches_faq_menu(self, client):
        sid, vid, _ = await start_fresh_session(client)
        d = (await select_option(client, sid, vid, "opt_faq", "start")).json()
        assert d["node"]["node_id"] == "faq_menu"

    async def test_faq_menu_has_options(self, client):
        sid, vid, _ = await start_fresh_session(client)
        d = (await select_option(client, sid, vid, "opt_faq", "start")).json()
        assert len(d["node"]["options"]) >= 5

    async def test_faq_option_resolves_faq_node(self, client):
        sid, vid, _ = await start_fresh_session(client)
        d0 = (await select_option(client, sid, vid, "opt_faq", "start")).json()
        faq_opt = d0["node"]["options"][0]
        d1 = (await select_option(client, sid, vid, faq_opt["id"], "faq_menu")).json()
        assert d1["node"]["node_id"] == faq_opt["next"]

    async def test_navigate_back_to_faq_menu(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await client.post(
            "/api/v1/chat/navigate",
            json={"session_id": sid, "visitor_id": vid, "target_node_id": "faq_menu"},
        )
        assert resp.json()["node_id"] == "faq_menu"

    async def test_navigate_back_to_start_from_faq(self, client):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_faq", "start")
        resp = await client.post(
            "/api/v1/chat/navigate",
            json={"session_id": sid, "visitor_id": vid, "target_node_id": "start"},
        )
        assert resp.json()["node_id"] == "start"


# ─────────────────────────────────────────────────────────────────────────────
# Invalid / Error Scenarios
# ─────────────────────────────────────────────────────────────────────────────

class TestInvalidFlowScenarios:
    async def test_option_not_on_node_returns_400(self, client):
        """opt_build doesn't exist on path_a0 — should be rejected."""
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")
        # Now on path_a0; try submitting an option that belongs to start
        resp = await select_option(client, sid, vid, "opt_build", "path_a0")
        assert resp.status_code == 400

    async def test_completely_unknown_option_returns_400(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await select_option(client, sid, vid, "opt_DOES_NOT_EXIST_12345", "start")
        assert resp.status_code == 400

    async def test_unknown_session_id_returns_error(self, client):
        resp = await select_option(
            client,
            "00000000-dead-beef-0000-000000000000",
            "00000000-dead-beef-0000-000000000001",
            "opt_build",
            "start",
        )
        # Should be 4xx or 500, never 200
        assert resp.status_code >= 400

    async def test_navigate_unknown_node_returns_400(self, client):
        sid, vid, _ = await start_fresh_session(client)
        resp = await client.post(
            "/api/v1/chat/navigate",
            json={"session_id": sid, "visitor_id": vid, "target_node_id": "GHOST_NODE"},
        )
        assert resp.status_code == 400

    async def test_cta_not_on_node_returns_400(self, client):
        sid, vid, _ = await start_fresh_session(client)
        # "start" node has no CTAs; cta_a1_strategy belongs to path_a1
        resp = await click_cta(client, sid, vid, "cta_a1_strategy", "start")
        assert resp.status_code == 400


# ─────────────────────────────────────────────────────────────────────────────
# Determinism
# ─────────────────────────────────────────────────────────────────────────────

class TestDeterministicBehavior:
    async def test_same_option_always_same_node(self, client):
        """opt_build must always transition to path_a0, no randomness."""
        results = set()
        for _ in range(5):
            sid, vid, _ = await start_fresh_session(client)
            d = (await select_option(client, sid, vid, "opt_build", "start")).json()
            results.add(d["node"]["node_id"])
        assert results == {"path_a0"}

    async def test_same_cta_always_same_response(self, client):
        results = set()
        for _ in range(3):
            sid, vid, _ = await start_fresh_session(client)
            await select_option(client, sid, vid, "opt_build", "start")
            d_a0 = (await select_option(client, sid, vid, "opt_a1", "path_a0")).json()
            assert "node" in d_a0, f"Unexpected response: {d_a0}"
            if d_a0["node"]["ctas"]:
                cta = d_a0["node"]["ctas"][0]
                resp = (
                    await click_cta(client, sid, vid, cta["id"], d_a0["node"]["node_id"])
                ).json()
                results.add(resp["cta_id"])
        if results:
            assert len(results) == 1, "CTA ID must be deterministic"

    async def test_lead_submit_always_returns_lead_submitted_node(self, client):
        for _ in range(3):
            sid, vid, _ = await start_fresh_session(client)
            data = (await submit_lead(client, sid, vid)).json()
            assert data["node"]["node_id"] == "lead_submitted"


# ─────────────────────────────────────────────────────────────────────────────
# CTA → Lead Capture Journey
# ─────────────────────────────────────────────────────────────────────────────

class TestCTALeadCaptureJourney:
    async def test_lead_trigger_cta_followed_by_lead_submit(self, client):
        """Full path: session → node with lead CTA → click CTA → submit lead."""
        sid, vid, _ = await start_fresh_session(client)
        # Navigate to path_a1 via opt_build → opt_a1
        await select_option(client, sid, vid, "opt_build", "start")
        d = (await select_option(client, sid, vid, "opt_a1", "path_a0")).json()
        assert "node" in d, f"Expected node in response, got: {d}"
        node = d["node"]

        # Find lead-trigger CTA
        lead_cta = next((c for c in node["ctas"] if c.get("trigger_lead")), None)
        if lead_cta is None:
            pytest.skip("No trigger_lead CTA on path_a1")

        cta_data = (
            await click_cta(client, sid, vid, lead_cta["id"], node["node_id"])
        ).json()
        assert cta_data["trigger_lead"] is True

        # Submit lead after CTA trigger
        lead_data = (
            await submit_lead(
                client, sid, vid,
                trigger_node=node["node_id"],
                trigger_cta=lead_cta["id"],
            )
        ).json()
        assert lead_data["success"] is True
        assert lead_data["node"]["node_id"] == "lead_submitted"
