import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    VisitorModel,
    SessionModel
)
from app.core.config import settings
from app.core.logging import logger


class SessionService:
    """
    Manages visitor identity, session lifecycle,
    state persistence, and returning visitor recognition.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    # ─── Visitor Management ──────────────────────────────────────────────────

    async def get_or_create_visitor(
        self,
        visitor_id: Optional[str] = None
    ) -> VisitorModel:
        """Retrieve existing visitor or create a new one."""

        if visitor_id:

            result = await self.db.execute(
                select(VisitorModel).where(
                    VisitorModel.id == visitor_id
                )
            )

            visitor = result.scalar_one_or_none()

            if visitor:
                await self._increment_visit(visitor)
                return visitor

            logger.warning(
                f"Visitor not found: {visitor_id}"
            )

        visitor = VisitorModel(
            id=str(uuid.uuid4()),
            visit_count=1,
            last_visited_at=datetime.now(timezone.utc),
            pages_visited=[],
            is_lead=False
        )

        self.db.add(visitor)

        await self.db.flush()

        logger.info(
            f"New visitor created: {visitor.id}"
        )

        return visitor

    async def _increment_visit(
        self,
        visitor: VisitorModel
    ):
        """Increment visitor statistics."""

        visitor.visit_count = (
            (visitor.visit_count or 0) + 1
        )

        visitor.last_visited_at = datetime.now(
            timezone.utc
        )

    async def is_returning_visitor(
        self,
        visitor_id: str
    ) -> bool:

        result = await self.db.execute(
            select(VisitorModel).where(
                VisitorModel.id == visitor_id
            )
        )

        visitor = result.scalar_one_or_none()

        if visitor:
            return (
                (visitor.visit_count or 1) > 1
            )

        return False

    # ─── Session Management ──────────────────────────────────────────────────

    async def create_session(
        self,
        visitor_id: str
    ) -> SessionModel:
        """Create a new chat session for a visitor."""

        now = datetime.now(timezone.utc)

        session = SessionModel(
            id=str(uuid.uuid4()),
            visitor_id=visitor_id,

            current_node_id="start",
            current_path=None,

            selected_services=[],
            conversation_history=[],

            exchange_count=0,

            is_active=True,
            lead_submitted=False,

            created_at=now,
            updated_at=now,
            last_active_at=now,

            meta={}
        )

        self.db.add(session)

        await self.db.flush()

        logger.info(
            f"Session created: {session.id} "
            f"for visitor: {visitor_id}"
        )

        return session

    async def get_session(
        self,
        session_id: str
    ) -> Optional[SessionModel]:

        result = await self.db.execute(
            select(SessionModel).where(
                SessionModel.id == session_id
            )
        )

        return result.scalar_one_or_none()

    async def get_visitor(
        self,
        visitor_id: str
    ) -> Optional[VisitorModel]:

        result = await self.db.execute(
            select(VisitorModel).where(
                VisitorModel.id == visitor_id
            )
        )

        return result.scalar_one_or_none()

    async def update_session_state(
        self,
        session: SessionModel,
        node_id: str,
        path: Optional[str] = None,
        service: Optional[str] = None,
        add_to_history: Optional[Dict[str, Any]] = None
    ):
        """Update session after a node transition."""

        now = datetime.now(timezone.utc)

        session.current_node_id = node_id
        session.last_active_at = now
        session.updated_at = now

        session.exchange_count = (
            (session.exchange_count or 0) + 1
        )

        if path:
            session.current_path = path

        if service:

            services = list(
                session.selected_services or []
            )

            if service not in services:
                services.append(service)

            session.selected_services = services

        if add_to_history:

            history = list(
                session.conversation_history or []
            )

            history.append({
                **add_to_history,
                "timestamp": now.isoformat()
            })

            session.conversation_history = history

        await self._sync_visitor_state(
            session.visitor_id,
            node_id,
            path,
            service
        )

    async def _sync_visitor_state(
        self,
        visitor_id: str,
        node_id: str,
        path: Optional[str],
        service: Optional[str]
    ):
        """Sync latest session state to visitor profile."""

        visitor = await self.get_visitor(visitor_id)

        if not visitor:
            logger.warning(
                f"Visitor state sync skipped. "
                f"Visitor not found: {visitor_id}"
            )
            return

        visitor.last_node_id = node_id

        visitor.last_visited_at = datetime.now(
            timezone.utc
        )

        if path:
            visitor.last_path = path

        if service:
            visitor.last_service = service

    async def mark_lead_submitted(
        self,
        session: SessionModel
    ):
        """Mark lead submission state."""

        session.lead_submitted = True

        visitor = await self.get_visitor(
            session.visitor_id
        )

        if visitor:
            visitor.is_lead = True

    async def touch_session(
        self,
        session: SessionModel
    ):
        """Update session heartbeat timestamp."""

        now = datetime.now(timezone.utc)

        session.last_active_at = now
        session.updated_at = now

    async def is_session_inactive(
        self,
        session: SessionModel
    ) -> bool:
        """
        Check if session has exceeded
        inactivity timeout threshold.
        """

        if not session.last_active_at:
            return False

        timeout = timedelta(
            seconds=settings.INACTIVITY_TIMEOUT_SECONDS
        )

        now = datetime.now(timezone.utc)

        last = session.last_active_at

        if last.tzinfo is None:
            last = last.replace(
                tzinfo=timezone.utc
            )

        return (now - last) > timeout

    async def track_page_view(
        self,
        visitor: VisitorModel,
        page_url: str
    ):
        """Track unique visited pages."""

        pages = list(
            visitor.pages_visited or []
        )

        if page_url not in pages:
            pages.append(page_url)

        visitor.pages_visited = pages

        visitor.last_visited_at = datetime.now(
            timezone.utc
        )