import uuid
from typing import Optional, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    LeadModel,
    SessionModel
)
from app.core.logging import logger


class LeadService:
    """
    Handles lead capture, validation,
    storage, and contact intent tracking.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def submit_lead(
        self,
        visitor_id: str,
        session_id: str,
        name: str,
        phone: str,
        description: Optional[str] = None,
        trigger_node: Optional[str] = None,
        trigger_cta: Optional[str] = None,
        selected_path: Optional[str] = None,
        selected_services: Optional[List[str]] = None,
        contact_intent: Optional[str] = None
    ) -> LeadModel:
        """Persist a new lead submission."""

        clean_name = name.strip()

        clean_phone = phone.strip()

        clean_description = (
            description.strip()
            if description
            else None
        )

        lead = LeadModel(
            id=str(uuid.uuid4()),

            visitor_id=visitor_id,
            session_id=session_id,

            name=clean_name,
            phone=clean_phone,

            description=clean_description,

            trigger_node=trigger_node,
            trigger_cta=trigger_cta,

            selected_path=selected_path,

            selected_services=(
                selected_services or []
            ),

            contact_intent=contact_intent,

            status="new"
        )

        self.db.add(lead)

        await self.db.flush()

        logger.info(
            f"Lead submitted: {lead.id} | "
            f"visitor: {visitor_id} | "
            f"name: {clean_name}"
        )

        return lead

    async def get_lead(
        self,
        lead_id: str
    ) -> Optional[LeadModel]:

        result = await self.db.execute(
            select(LeadModel).where(
                LeadModel.id == lead_id
            )
        )

        return result.scalar_one_or_none()

    async def check_duplicate_lead(
        self,
        visitor_id: str,
        session_id: Optional[str] = None
    ) -> bool:
        """
        Check whether a visitor
        already submitted a lead.
        """

        query = select(LeadModel).where(
            LeadModel.visitor_id == visitor_id
        )

        if session_id:
            query = query.where(
                LeadModel.session_id == session_id
            )

        result = await self.db.execute(query)

        return (
            result.scalar_one_or_none()
            is not None
        )