"""
ChatbotOrchestrator — central coordinator connecting all services.
"""
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.flows.conversation_engine import ConversationEngine
from app.services.session_service import SessionService
from app.services.lead_service import LeadService
from app.services.analytics_service import AnalyticsService
from app.schemas.schemas import (
    StartSessionResponse, OptionSelectResponse, CTAResponse,
    LeadSubmitResponse, InactivityResponse, PageViewResponse,
    NodeResponseSchema, CTASchema,
)
from app.core.logging import logger


class ChatbotOrchestrator:
    def __init__(self, db: AsyncSession, engine: ConversationEngine):
        self.db = db
        self.engine = engine
        self.session_svc = SessionService(db)
        self.lead_svc = LeadService(db)
        self.analytics_svc = AnalyticsService(db)

    async def start_session(self, visitor_id=None, page_url=None) -> StartSessionResponse:
        visitor = await self.session_svc.get_or_create_visitor(visitor_id)
        is_returning = await self.session_svc.is_returning_visitor(visitor.id)
        session = await self.session_svc.create_session(visitor.id)
        if page_url:
            await self.session_svc.track_page_view(visitor, page_url)
        node = self.engine.resolve_node(
            "start",
            exchange_count=session.exchange_count,
            current_path=session.current_path,
        )
        greeting = None
        if is_returning:
            greeting = self.engine.get_returning_visitor_greeting(
                last_path=visitor.last_path,
                last_service=visitor.last_service,
                last_node_id=visitor.last_node_id,
            )
        await self.session_svc.update_session_state(
            session, node_id="start",
            add_to_history={"node": "start", "type": "session_start"},
        )
        await self.analytics_svc.track_node_visit(
            session_id=session.id, visitor_id=visitor.id, node_id="start",
        )
        return StartSessionResponse(
            session_id=session.id, visitor_id=visitor.id,
            is_returning=is_returning, greeting=greeting, node=node,
        )

    async def select_option(self, session_id, visitor_id, option_id, current_node_id) -> OptionSelectResponse:
        session = await self.session_svc.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        # validate_option checks option exists on node
        if not self.engine.validate_option(current_node_id, option_id):
            raise ValueError(f"Option '{option_id}' not found on node '{current_node_id}'")
        # resolve_transition returns next node id
        next_node_id = self.engine.resolve_transition(current_node_id, option_id)
        if not next_node_id:
            raise ValueError(f"No transition from '{current_node_id}' via '{option_id}'")
        node = self.engine.resolve_node(
            next_node_id,
            exchange_count=session.exchange_count,
            current_path=session.current_path,
        )
        await self.session_svc.update_session_state(
            session, node_id=next_node_id,
            add_to_history={"node": next_node_id, "option": option_id, "type": "option"},
        )
        await self.analytics_svc.track_option_click(
            session_id=session_id, visitor_id=visitor_id,
            node_id=current_node_id, option_id=option_id, path=session.current_path,
        )
        await self.analytics_svc.track_node_visit(
            session_id=session_id, visitor_id=visitor_id,
            node_id=next_node_id, path=session.current_path,
        )
        return OptionSelectResponse(session_id=session_id, node=node)

    async def click_cta(self, session_id, visitor_id, cta_id, current_node_id) -> CTAResponse:
        session = await self.session_svc.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        # validate_cta returns the raw dict or None
        cta_data = self.engine.validate_cta(current_node_id, cta_id)
        if not cta_data:
            raise ValueError(f"CTA '{cta_id}' not found on node '{current_node_id}'")
        trigger_lead = cta_data.get("trigger_lead", False)
        link = cta_data.get("link", "")
        await self.analytics_svc.track_cta_click(
            session_id=session_id, visitor_id=visitor_id,
            node_id=current_node_id, cta_id=cta_id, path=session.current_path,
        )
        node = None
        if trigger_lead:
            node = self.engine.resolve_node(
                "lead_capture",
                exchange_count=session.exchange_count,
                current_path=session.current_path,
            )
            await self.analytics_svc.track_node_visit(
                session_id=session_id, visitor_id=visitor_id,
                node_id="lead_capture", path=session.current_path,
            )
        return CTAResponse(
            session_id=session_id, cta_id=cta_id,
            link=link, trigger_lead=trigger_lead, node=node,
        )

    async def submit_lead(self, session_id, visitor_id, name, phone,
                          description=None, trigger_node=None, trigger_cta=None) -> LeadSubmitResponse:
        session = await self.session_svc.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        lead = await self.lead_svc.submit_lead(
            visitor_id=visitor_id, session_id=session_id,
            name=name, phone=phone, description=description,
            trigger_node=trigger_node, trigger_cta=trigger_cta,
            selected_path=session.current_path,
            selected_services=session.selected_services,
        )
        await self.session_svc.mark_lead_submitted(session)
        await self.analytics_svc.track_lead_submit(
            session_id=session_id, visitor_id=visitor_id,
            lead_id=lead.id, path=session.current_path,
        )
        node = self.engine.resolve_node(
            "lead_submitted",
            exchange_count=session.exchange_count,
            current_path=session.current_path,
        )
        await self.analytics_svc.track_node_visit(
            session_id=session_id, visitor_id=visitor_id,
            node_id="lead_submitted", path=session.current_path,
        )
        return LeadSubmitResponse(success=True, lead_id=lead.id, node=node)

    async def handle_inactivity(self, session_id, visitor_id, current_node_id) -> InactivityResponse:
        session = await self.session_svc.get_session(session_id)
        if not session:
            return InactivityResponse(prompt="", should_show=False)
        is_inactive = await self.session_svc.is_session_inactive(session)
        if not is_inactive:
            return InactivityResponse(prompt="", should_show=False)
        await self.analytics_svc.track_inactivity(
            session_id=session_id, visitor_id=visitor_id, node_id=current_node_id,
        )
        prompt = self.engine.get_inactivity_prompt(session.exchange_count)
        return InactivityResponse(prompt=prompt, should_show=True)

    async def handle_page_view(self, visitor_id, session_id, page_url, page_slug=None) -> PageViewResponse:
        visitor = await self.session_svc.get_visitor(visitor_id)
        if not visitor:
            visitor = await self.session_svc.get_or_create_visitor(None)
        await self.session_svc.track_page_view(visitor, page_url)
        await self.analytics_svc.track_page_view(
            session_id=session_id, visitor_id=visitor.id, page_url=page_url,
        )
        context_prompt = None
        if page_slug:
            context_prompt = self.engine.get_service_context_prompt(page_slug)
        return PageViewResponse(acknowledged=True, context_prompt=context_prompt)

    async def navigate_to(self, session_id, visitor_id, target_node_id) -> NodeResponseSchema:
        session = await self.session_svc.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        node_data = self.engine.flow.get_node(target_node_id)
        if not node_data:
            raise ValueError(f"Unknown node: '{target_node_id}'")
        resolved = self.engine.resolve_node(
            target_node_id,
            exchange_count=session.exchange_count,
            current_path=session.current_path,
        )
        await self.session_svc.update_session_state(
            session, node_id=target_node_id,
            add_to_history={"node": target_node_id, "type": "navigate"},
        )
        await self.analytics_svc.track_node_visit(
            session_id=session_id, visitor_id=visitor_id,
            node_id=target_node_id, path=session.current_path,
        )
        return resolved
