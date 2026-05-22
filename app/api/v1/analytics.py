from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.services.analytics_service import AnalyticsService
from app.schemas.schemas import AnalyticsSummaryResponse
from app.core.logging import logger

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/summary", response_model=AnalyticsSummaryResponse, summary="Get analytics summary")
async def get_summary(db: AsyncSession = Depends(get_db)):
    """
    Returns a high-level analytics summary including session counts,
    lead conversion rate, top paths, and top services.
    """
    try:
        service = AnalyticsService(db)
        data = await service.get_summary()
        return AnalyticsSummaryResponse(**data)
    except Exception as e:
        logger.error(f"Error getting analytics: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
