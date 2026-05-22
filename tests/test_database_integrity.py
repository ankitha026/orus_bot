"""
test_database_integrity.py
==========================
Verify actual database state after API calls using direct SQLAlchemy queries.

Tests:
  - Visitor creation and reuse
  - Session creation and updates
  - Lead insertion
  - Analytics event insertion
  - Cascade relationships
  - Data correctness (field values match what was sent)
"""

import pytest
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    VisitorModel,
    SessionModel,
    LeadModel,
    AnalyticsEventModel,
)
from tests.conftest import (
    start_fresh_session,
    select_option,
    submit_lead,
)


# ─────────────────────────────────────────────────────────────────────────────
# Visitor Table
# ─────────────────────────────────────────────────────────────────────────────

class TestVisitorCreation:
    async def test_new_session_creates_one_visitor(self, client, db_session):
        before = await db_session.scalar(select(func.count(VisitorModel.id)))
        await start_fresh_session(client)
        after = await db_session.scalar(select(func.count(VisitorModel.id)))
        assert after == before + 1

    async def test_visitor_row_has_correct_defaults(self, client, db_session):
        _, vid, _ = await start_fresh_session(client)
        result = await db_session.execute(
            select(VisitorModel).where(VisitorModel.id == vid)
        )
        visitor = result.scalar_one_or_none()
        assert visitor is not None
        assert visitor.visit_count >= 1
        assert visitor.is_lead is False
        assert isinstance(visitor.pages_visited, list)

    async def test_returning_visitor_increments_visit_count(self, client, db_session):
        _, vid, _ = await start_fresh_session(client)

        # Query original count
        r1 = await db_session.execute(
            select(VisitorModel).where(VisitorModel.id == vid)
        )
        count_before = r1.scalar_one().visit_count

        # Second visit
        await start_fresh_session(client, visitor_id=vid)
        await db_session.refresh(
            (await db_session.execute(select(VisitorModel).where(VisitorModel.id == vid))).scalar_one()
        )
        r2 = await db_session.execute(
            select(VisitorModel).where(VisitorModel.id == vid)
        )
        count_after = r2.scalar_one().visit_count
        assert count_after > count_before

    async def test_two_sessions_two_visitors(self, client, db_session):
        _, vid1, _ = await start_fresh_session(client)
        _, vid2, _ = await start_fresh_session(client)
        assert vid1 != vid2

        result = await db_session.execute(
            select(VisitorModel).where(VisitorModel.id.in_([vid1, vid2]))
        )
        visitors = result.scalars().all()
        assert len(visitors) == 2

    async def test_unknown_visitor_id_creates_new_visitor(self, client, db_session):
        fake_id = "00000000-0000-0000-0000-aabbccddeeff"
        _, vid, _ = await start_fresh_session(client, visitor_id=fake_id)
        # New visitor created (fake_id not found, so a new one is issued)
        result = await db_session.execute(
            select(VisitorModel).where(VisitorModel.id == vid)
        )
        assert result.scalar_one_or_none() is not None


# ─────────────────────────────────────────────────────────────────────────────
# Session Table
# ─────────────────────────────────────────────────────────────────────────────

class TestSessionCreation:
    async def test_session_created_on_start(self, client, db_session):
        sid, _, _ = await start_fresh_session(client)
        result = await db_session.execute(
            select(SessionModel).where(SessionModel.id == sid)
        )
        session = result.scalar_one_or_none()
        assert session is not None

    async def test_session_starts_at_start_node(self, client, db_session):
        sid, _, _ = await start_fresh_session(client)
        result = await db_session.execute(
            select(SessionModel).where(SessionModel.id == sid)
        )
        session = result.scalar_one()
        assert session.current_node_id == "start"

    async def test_session_is_active_on_creation(self, client, db_session):
        sid, _, _ = await start_fresh_session(client)
        result = await db_session.execute(
            select(SessionModel).where(SessionModel.id == sid)
        )
        session = result.scalar_one()
        assert session.is_active is True

    async def test_session_linked_to_visitor(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        result = await db_session.execute(
            select(SessionModel).where(SessionModel.id == sid)
        )
        session = result.scalar_one()
        assert session.visitor_id == vid

    async def test_option_select_updates_session_node(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")

        result = await db_session.execute(
            select(SessionModel).where(SessionModel.id == sid)
        )
        session = result.scalar_one()
        assert session.current_node_id == "path_a0"

    async def test_session_exchange_count_increments(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")

        result = await db_session.execute(
            select(SessionModel).where(SessionModel.id == sid)
        )
        session = result.scalar_one()
        assert session.exchange_count >= 1

    async def test_session_conversation_history_updated(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")

        result = await db_session.execute(
            select(SessionModel).where(SessionModel.id == sid)
        )
        session = result.scalar_one()
        assert isinstance(session.conversation_history, list)
        assert len(session.conversation_history) >= 1

    async def test_lead_submitted_flag_set_after_lead(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await submit_lead(client, sid, vid)

        result = await db_session.execute(
            select(SessionModel).where(SessionModel.id == sid)
        )
        session = result.scalar_one()
        assert session.lead_submitted is True


# ─────────────────────────────────────────────────────────────────────────────
# Lead Table
# ─────────────────────────────────────────────────────────────────────────────

class TestLeadInsertion:
    async def test_lead_row_created(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        resp_data = (await submit_lead(client, sid, vid)).json()
        lead_id = resp_data["lead_id"]

        result = await db_session.execute(
            select(LeadModel).where(LeadModel.id == lead_id)
        )
        lead = result.scalar_one_or_none()
        assert lead is not None

    async def test_lead_name_stored_correctly(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        resp_data = (await submit_lead(client, sid, vid, name="John Doe")).json()
        lead_id = resp_data["lead_id"]

        result = await db_session.execute(
            select(LeadModel).where(LeadModel.id == lead_id)
        )
        lead = result.scalar_one()
        assert lead.name == "John Doe"

    async def test_lead_phone_stored_correctly(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        resp_data = (await submit_lead(client, sid, vid, phone="9876543210")).json()
        lead_id = resp_data["lead_id"]

        result = await db_session.execute(
            select(LeadModel).where(LeadModel.id == lead_id)
        )
        lead = result.scalar_one()
        assert lead.phone == "9876543210"

    async def test_lead_linked_to_visitor_and_session(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        resp_data = (await submit_lead(client, sid, vid)).json()
        lead_id = resp_data["lead_id"]

        result = await db_session.execute(
            select(LeadModel).where(LeadModel.id == lead_id)
        )
        lead = result.scalar_one()
        assert lead.visitor_id == vid
        assert lead.session_id == sid

    async def test_lead_status_is_new(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        resp_data = (await submit_lead(client, sid, vid)).json()
        lead_id = resp_data["lead_id"]

        result = await db_session.execute(
            select(LeadModel).where(LeadModel.id == lead_id)
        )
        lead = result.scalar_one()
        assert lead.status == "new"

    async def test_visitor_is_lead_flag_set(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await submit_lead(client, sid, vid)

        result = await db_session.execute(
            select(VisitorModel).where(VisitorModel.id == vid)
        )
        visitor = result.scalar_one()
        assert visitor.is_lead is True

    async def test_lead_trigger_node_stored(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        resp_data = (
            await submit_lead(client, sid, vid, trigger_node="path_a1")
        ).json()
        lead_id = resp_data["lead_id"]

        result = await db_session.execute(
            select(LeadModel).where(LeadModel.id == lead_id)
        )
        lead = result.scalar_one()
        assert lead.trigger_node == "path_a1"


# ─────────────────────────────────────────────────────────────────────────────
# Analytics Events Table
# ─────────────────────────────────────────────────────────────────────────────

class TestAnalyticsEventsInDB:
    async def test_session_start_creates_node_visit_event(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "node_visit",
            )
        )
        events = result.scalars().all()
        assert len(events) >= 1

    async def test_option_select_creates_option_click_event(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")

        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "option_click",
            )
        )
        events = result.scalars().all()
        assert len(events) >= 1
        assert any(e.option_id == "opt_build" for e in events)

    async def test_lead_submit_creates_lead_event(self, client, db_session):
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

    async def test_page_view_creates_page_view_event(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await client.post(
            "/api/v1/chat/page/view",
            json={
                "visitor_id": vid,
                "session_id": sid,
                "page_url": "https://orus.studio/services/mobile",
            },
        )

        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.visitor_id == vid,
                AnalyticsEventModel.event_type == "page_view",
            )
        )
        events = result.scalars().all()
        assert len(events) >= 1

    async def test_events_linked_to_correct_session(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")

        result = await db_session.execute(
            select(AnalyticsEventModel).where(
                AnalyticsEventModel.session_id == sid
            )
        )
        events = result.scalars().all()
        for event in events:
            assert event.session_id == sid
            assert event.visitor_id == vid

    async def test_multiple_options_create_multiple_events(self, client, db_session):
        sid, vid, _ = await start_fresh_session(client)
        await select_option(client, sid, vid, "opt_build", "start")

        d = (await select_option(client, sid, vid, "opt_build", "start")).json()
        opt_a0 = d.get("node", {}).get("options", [{}])[0]
        if opt_a0.get("id"):
            await select_option(client, sid, vid, opt_a0["id"], "path_a0")

        result = await db_session.execute(
            select(func.count(AnalyticsEventModel.id)).where(
                AnalyticsEventModel.session_id == sid,
                AnalyticsEventModel.event_type == "option_click",
            )
        )
        count = result.scalar()
        assert count >= 2
