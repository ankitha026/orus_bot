import uuid
from typing import Optional, Dict, Any, List

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    AnalyticsEventModel,
    SessionModel,
    LeadModel,
    VisitorModel
)
from app.core.config import settings
from app.core.logging import logger


class AnalyticsService:
    """
    Tracks conversation events for:
    - funnel analysis
    - conversion metrics
    - drop-off detection
    """

    EVENT_NODE_VISIT = "node_visit"
    EVENT_OPTION_CLICK = "option_click"
    EVENT_CTA_CLICK = "cta_click"
    EVENT_DROP_OFF = "drop_off"
    EVENT_LEAD_SUBMIT = "lead_submit"
    EVENT_PAGE_VIEW = "page_view"
    EVENT_INACTIVITY = "inactivity"

    VALID_EVENT_TYPES = {
        EVENT_NODE_VISIT,
        EVENT_OPTION_CLICK,
        EVENT_CTA_CLICK,
        EVENT_DROP_OFF,
        EVENT_LEAD_SUBMIT,
        EVENT_PAGE_VIEW,
        EVENT_INACTIVITY,
    }

    def __init__(self, db: AsyncSession):
        self.db = db

    async def track(
        self,
        session_id: str,
        visitor_id: str,
        event_type: str,
        node_id: Optional[str] = None,
        option_id: Optional[str] = None,
        cta_id: Optional[str] = None,
        path: Optional[str] = None,
        service: Optional[str] = None,
        page_url: Optional[str] = None,
        meta: Optional[Dict[str, Any]] = None
    ):
        """Persist analytics tracking event."""

        if not settings.ANALYTICS_ENABLED:
            return

        if event_type not in self.VALID_EVENT_TYPES:

            logger.warning(
                f"Invalid analytics event type: "
                f"{event_type}"
            )

            return

        event = AnalyticsEventModel(
            id=str(uuid.uuid4()),

            session_id=session_id,
            visitor_id=visitor_id,

            event_type=event_type,

            node_id=node_id,
            option_id=option_id,
            cta_id=cta_id,

            path=path,
            service=service,

            page_url=page_url,

            meta=meta or {}
        )

        self.db.add(event)

        await self.db.flush()

    async def track_node_visit(
        self,
        session_id: str,
        visitor_id: str,
        node_id: str,
        path: Optional[str] = None
    ):
        await self.track(
            session_id,
            visitor_id,
            self.EVENT_NODE_VISIT,
            node_id=node_id,
            path=path
        )

    async def track_option_click(
        self,
        session_id: str,
        visitor_id: str,
        node_id: str,
        option_id: str,
        path: Optional[str] = None
    ):
        await self.track(
            session_id,
            visitor_id,
            self.EVENT_OPTION_CLICK,
            node_id=node_id,
            option_id=option_id,
            path=path
        )

    async def track_cta_click(
        self,
        session_id: str,
        visitor_id: str,
        node_id: str,
        cta_id: str,
        path: Optional[str] = None,
        service: Optional[str] = None
    ):
        await self.track(
            session_id,
            visitor_id,
            self.EVENT_CTA_CLICK,
            node_id=node_id,
            cta_id=cta_id,
            path=path,
            service=service
        )

    async def track_lead_submit(
        self,
        session_id: str,
        visitor_id: str,
        lead_id: str,
        path: Optional[str] = None
    ):
        await self.track(
            session_id,
            visitor_id,
            self.EVENT_LEAD_SUBMIT,
            path=path,
            meta={"lead_id": lead_id}
        )

    async def track_page_view(
        self,
        session_id: Optional[str],
        visitor_id: str,
        page_url: str
    ):
        sid = session_id or "unknown"

        await self.track(
            sid,
            visitor_id,
            self.EVENT_PAGE_VIEW,
            page_url=page_url
        )

    async def track_inactivity(
        self,
        session_id: str,
        visitor_id: str,
        node_id: str
    ):
        await self.track(
            session_id,
            visitor_id,
            self.EVENT_INACTIVITY,
            node_id=node_id
        )

    async def get_summary(self) -> Dict[str, Any]:
        """Return high-level analytics summary."""

        total_sessions = await self.db.scalar(
            select(func.count(SessionModel.id))
        )

        total_visitors = await self.db.scalar(
            select(func.count(VisitorModel.id))
        )

        total_leads = await self.db.scalar(
            select(func.count(LeadModel.id))
        )

        total_events = await self.db.scalar(
            select(func.count(AnalyticsEventModel.id))
        )

        total_sessions = total_sessions or 0
        total_visitors = total_visitors or 0
        total_leads = total_leads or 0
        total_events = total_events or 0

        lead_rate = (
            round(
                (total_leads / total_sessions) * 100,
                2
            )
            if total_sessions
            else 0.0
        )

        # ─── Top Paths ──────────────────────────────────────────────────────

        path_rows = await self.db.execute(
            select(
                AnalyticsEventModel.path,
                func.count(
                    AnalyticsEventModel.id
                ).label("visits")
            )
            .where(
                AnalyticsEventModel.event_type ==
                self.EVENT_NODE_VISIT,

                AnalyticsEventModel.path.isnot(None)
            )
            .group_by(
                AnalyticsEventModel.path
            )
            .order_by(
                func.count(
                    AnalyticsEventModel.id
                ).desc()
            )
            .limit(10)
        )

        top_paths = [
            {
                "path": row.path,
                "visits": row.visits
            }
            for row in path_rows
        ]

        # ─── Top Services ───────────────────────────────────────────────────

        service_rows = await self.db.execute(
            select(
                AnalyticsEventModel.service,
                func.count(
                    AnalyticsEventModel.id
                ).label("count")
            )
            .where(
                AnalyticsEventModel.service.isnot(None)
            )
            .group_by(
                AnalyticsEventModel.service
            )
            .order_by(
                func.count(
                    AnalyticsEventModel.id
                ).desc()
            )
            .limit(10)
        )

        top_services = [
            {
                "service": row.service,
                "count": row.count
            }
            for row in service_rows
        ]

        return {
            "total_sessions": total_sessions,
            "total_visitors": total_visitors,
            "total_leads": total_leads,
            "total_events": total_events,

            "lead_conversion_rate": lead_rate,

            "top_paths": top_paths,
            "top_services": top_services,

            "funnel": []
        }