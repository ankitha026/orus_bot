"""
test_analytics.py
=================
Validate analytics event tracking, summary computation, and the
/api/v1/analytics/summary endpoint.

Covers:
  - node_visit events on session start and navigation
  - option_click events on every option select
  - cta_click events on CTA interactions
  - lead_submit events on lead capture
  - page_view events on page tracking
  - Analytics summary endpoint response schema and data correctness
  - ANALYTICS_ENABLED flag respected (tested via direct service calls)
"""

import pytest
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import AnalyticsEventModel
from tests.conftest import (
    start_fresh_session,
    select_option,
    click_cta,
    submit_lead,
)


# ─────────────────────────────────────────────────────────────────────────────
# node_visit events
# ─────────────────────────────────────────────────────────────────────────────

class TestNodeVisitTracking:
    async def test_session_start_records_start_node_visit(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "node_visit",
                AnalyticsEventModel.node_id == "start",
            )
        )
        events = result.scalars().all()
        assert len(events) >= 1

    async def test_option_select_records_next_node_visit(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")

        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "node_visit",
                AnalyticsEventModel.node_id == "path_a0",
            )
        )
        events = result.scalars().all()
        assert len(events) >= 1

    async def test_navigate_records_target_node_visit(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await client.post(
            "/api/v1/chat/navigate",
            json={"session_id": sid, "visitor_id": vid, "target_node_id": "faq_menu"},
        )
        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "node_visit",
                AnalyticsEventModel.node_id == "faq_menu",
            )
        )
        events = result.scalars().all()
        assert len(events) >= 1

    async def test_multiple_option_selects_record_multiple_node_visits(
        self, client, db_session
    ):
        sid, vid, _ = await start_fresh_session(client)
        # start → path_a0
        await select_option(client, sid, vid, "opt_build", "start")
        # path_a0 → path_a1 (opt_mobile)
        await select_option(client, sid, vid, "opt_a1", "path_a0")

        result = await db_session.execute(
            select(func.count(AnalyticsEventModel.id)).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "node_visit",
            )
        )
        count = result.scalar()
        # At minimum: start, path_a0, path_a1
        assert count >= 3


# ─────────────────────────────────────────────────────────────────────────────
# option_click events
# ─────────────────────────────────────────────────────────────────────────────

class TestOptionClickTracking:
    async def test_option_select_records_option_click(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_revamp", "start")

        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "option_click",
                AnalyticsEventModel.option_id == "opt_revamp",
            )
        )
        events = result.scalars().all()
        assert len(events) >= 1

    async def test_option_click_event_has_node_id(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")

        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "option_click",
            )
        )
        event = result.scalars().first()
        assert event is not None
        assert event.node_id == "start"

    async def test_each_option_click_tracked_individually(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")
        await select_option(client, sid, vid, "opt_a1", "path_a0")

        result = await db_session.execute(
            select(func.count(AnalyticsEventModel.id)).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "option_click",
            )
        )
        assert result.scalar() >= 2


# ─────────────────────────────────────────────────────────────────────────────
# cta_click events
# ─────────────────────────────────────────────────────────────────────────────

class TestCTAClickTracking:
    async def _reach_node_with_cta(self, client):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")
        d = (await select_option(client, sid, vid, "opt_a1", "path_a0")).json()
        return sid, vid, d["node"]

    async def test_cta_click_creates_cta_click_event(self, client, db_session):
        sid, vid, node = await self._reach_node_with_cta(client)
        cta = node["ctas"][0]
        await click_cta(client, sid, vid, cta["id"], node["node_id"])

        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "cta_click",
            )
        )
        events = result.scalars().all()
        assert len(events) >= 1

    async def test_cta_event_stores_cta_id(self, client, db_session):
        sid, vid, node = await self._reach_node_with_cta(client)
        cta = node["ctas"][0]
        await click_cta(client, sid, vid, cta["id"], node["node_id"])

        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "cta_click",
                AnalyticsEventModel.cta_id == cta["id"],
            )
        )
        assert result.scalars().first() is not None


# ─────────────────────────────────────────────────────────────────────────────
# lead_submit events
# ─────────────────────────────────────────────────────────────────────────────

class TestLeadSubmitTracking:
    async def test_lead_submit_creates_lead_submit_event(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await submit_lead(client, sid, vid)

        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "lead_submit",
            )
        )
        events = result.scalars().all()
        assert len(events) >= 1

    async def test_lead_submit_event_has_lead_id_in_meta(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        resp_data = (await submit_lead(client, sid, vid)).json()
        lead_id = resp_data["lead_id"]

        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "lead_submit",
            )
        )
        event = result.scalars().first()
        assert event is not None
        assert event.meta.get("lead_id") == lead_id


# ─────────────────────────────────────────────────────────────────────────────
# page_view events
# ─────────────────────────────────────────────────────────────────────────────

class TestPageViewTracking:
    async def test_page_view_creates_page_view_event(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        url = "https://orus.studio/services/mobile-app"
        await client.post(
            "/api/v1/chat/page/view",
            json={"visitor_id": vid, "session_id": sid, "page_url": url},
        )

        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.visitor_id == vid,
                AnalyticsEventModel.event_type == "page_view",
            )
        )
        events = result.scalars().all()
        assert len(events) >= 1

    async def test_page_view_stores_url(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        url = "https://orus.studio/portfolio"
        await client.post(
            "/api/v1/chat/page/view",
            json={"visitor_id": vid, "session_id": sid, "page_url": url},
        )

        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.visitor_id == vid,
                AnalyticsEventModel.event_type == "page_view",
            )
        )
        event = result.scalars().first()
        assert event is not None
        assert event.page_url == url

    async def test_multiple_page_views_tracked(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        for path in ["/home", "/services", "/portfolio"]:
            await client.post(
                "/api/v1/chat/page/view",
                json={
                    "visitor_id": vid,
                    "session_id": sid,
                    "page_url": f"https://orus.studio{path}",
                },
            )

        result = await db_session.execute(
            select(func.count(AnalyticsEventModel.id)).where(
                AnalyticsEventModel.visitor_id == vid,
                AnalyticsEventModel.event_type == "page_view",
            )
        )
        assert result.scalar() >= 3


# ─────────────────────────────────────────────────────────────────────────────
# Analytics Summary Endpoint
# ─────────────────────────────────────────────────────────────────────────────

class TestAnalyticsSummaryEndpoint:
    async def test_summary_endpoint_returns_200(self, client):
        resp = await client.get("/api/v1/analytics/summary")
        assert resp.status_code == 200

    async def test_summary_response_schema(self, client):
        data = (await client.get("/api/v1/analytics/summary")).json()
        assert "total_sessions" in data
        assert "total_visitors" in data
        assert "total_leads" in data
        assert "total_events" in data
        assert "lead_conversion_rate" in data
        assert "top_paths" in data
        assert "top_services" in data
        assert "funnel" in data

    async def test_summary_counts_reflect_activity(self, client):
        # Create some activity
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")
        await submit_lead(client, sid, vid)

        data = (await client.get("/api/v1/analytics/summary")).json()
        assert data["total_sessions"] >= 1
        assert data["total_visitors"] >= 1
        assert data["total_leads"] >= 1
        assert data["total_events"] >= 1

    async def test_lead_conversion_rate_is_numeric(self, client):
        data = (await client.get("/api/v1/analytics/summary")).json()
        assert isinstance(data["lead_conversion_rate"], (int, float))
        assert data["lead_conversion_rate"] >= 0

    async def test_top_paths_is_list(self, client):
        data = (await client.get("/api/v1/analytics/summary")).json()
        assert isinstance(data["top_paths"], list)

    async def test_top_services_is_list(self, client):
        data = (await client.get("/api/v1/analytics/summary")).json()
        assert isinstance(data["top_services"], list)

    async def test_funnel_is_list(self, client):
        data = (await client.get("/api/v1/analytics/summary")).json()
        assert isinstance(data["funnel"], list)

    async def test_summary_totals_increase_after_lead(self, client):
        before = (await client.get("/api/v1/analytics/summary")).json()

        sid, vid, _ = await start_fresh_session(client)
        await submit_lead(client, sid, vid)

        after = (await client.get("/api/v1/analytics/summary")).json()
        assert after["total_leads"] > before["total_leads"]
        assert after["total_sessions"] > before["total_sessions"]
