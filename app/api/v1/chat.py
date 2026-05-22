from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.flows.flow_loader import get_flow_loader
from app.flows.conversation_engine import ConversationEngine
from app.services.chatbot_service import ChatbotOrchestrator
from app.schemas.schemas import (
    StartSessionRequest, StartSessionResponse,
    SelectOptionRequest, OptionSelectResponse,
    SelectCTARequest, CTAResponse,
    SubmitLeadRequest, LeadSubmitResponse,
    InactivityPingRequest, InactivityResponse,
    PageViewRequest, PageViewResponse,
    NavigateRequest, NodeResponseSchema
)
from app.core.logging import logger

router = APIRouter(prefix="/chat", tags=["Conversation"])


def get_orchestrator(db: AsyncSession = Depends(get_db)) -> ChatbotOrchestrator:
    flow_loader = get_flow_loader()
    engine = ConversationEngine(flow_loader)
    return ChatbotOrchestrator(db, engine)


@router.post("/session/start", response_model=StartSessionResponse, summary="Start or restore a chat session")
async def start_session(
    request: StartSessionRequest,
    orchestrator: ChatbotOrchestrator = Depends(get_orchestrator)
):
    """
    Initialize a new chat session. Accepts optional visitor_id for returning visitor recognition.
    Returns the start node and any returning visitor greeting.
    """
    try:
        return await orchestrator.start_session(
            visitor_id=request.visitor_id,
            page_url=request.page_url
        )
    except Exception as e:
        logger.error(f"Error starting session: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/option/select", response_model=OptionSelectResponse, summary="Select a conversation option")
async def select_option(
    request: SelectOptionRequest,
    orchestrator: ChatbotOrchestrator = Depends(get_orchestrator)
):
    """
    Process a user option selection. Validates the option against the current node,
    resolves the next node, and returns the structured response.
    """
    try:
        return await orchestrator.select_option(
            session_id=request.session_id,
            visitor_id=request.visitor_id,
            option_id=request.option_id,
            current_node_id=request.current_node_id
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error selecting option: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/cta/click", response_model=CTAResponse, summary="Handle CTA button click")
async def click_cta(
    request: SelectCTARequest,
    orchestrator: ChatbotOrchestrator = Depends(get_orchestrator)
):
    """
    Process a CTA click. If the CTA triggers lead capture, returns the lead form node.
    """
    try:
        return await orchestrator.click_cta(
            session_id=request.session_id,
            visitor_id=request.visitor_id,
            cta_id=request.cta_id,
            current_node_id=request.current_node_id
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error processing CTA: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/lead/submit", response_model=LeadSubmitResponse, summary="Submit lead capture form")
async def submit_lead(
    request: SubmitLeadRequest,
    orchestrator: ChatbotOrchestrator = Depends(get_orchestrator)
):
    """
    Submit lead contact information. Validates input, stores lead, and returns
    the post-submission confirmation node.
    """
    try:
        return await orchestrator.submit_lead(
            session_id=request.session_id,
            visitor_id=request.visitor_id,
            name=request.name,
            phone=request.phone,
            description=request.description,
            trigger_node=request.trigger_node,
            trigger_cta=request.trigger_cta
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error submitting lead: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/inactivity/ping", response_model=InactivityResponse, summary="Check and generate inactivity prompt")
async def inactivity_ping(
    request: InactivityPingRequest,
    orchestrator: ChatbotOrchestrator = Depends(get_orchestrator)
):
    """
    Called by the frontend on a timer. Returns a contextual recovery prompt
    if the session has been inactive beyond the configured threshold.
    """
    try:
        return await orchestrator.handle_inactivity(
            session_id=request.session_id,
            visitor_id=request.visitor_id,
            current_node_id=request.current_node_id
        )
    except Exception as e:
        logger.error(f"Error handling inactivity: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/page/view", response_model=PageViewResponse, summary="Track page view and get context prompt")
async def page_view(
    request: PageViewRequest,
    orchestrator: ChatbotOrchestrator = Depends(get_orchestrator)
):
    """
    Track a visitor page view. Returns an optional context-aware chatbot prompt
    if the visitor is viewing a known service page.
    """
    try:
        return await orchestrator.handle_page_view(
            visitor_id=request.visitor_id,
            session_id=request.session_id,
            page_url=request.page_url,
            page_slug=request.page_slug
        )
    except Exception as e:
        logger.error(f"Error tracking page view: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/navigate", response_model=NodeResponseSchema, summary="Navigate directly to a named node")
async def navigate(
    request: NavigateRequest,
    orchestrator: ChatbotOrchestrator = Depends(get_orchestrator)
):
    """
    Navigate directly to a node by ID (e.g., 'faq_menu', 'start').
    Used for persistent buttons like 'FAQ', 'Back to Start'.
    """
    try:
        return await orchestrator.navigate_to(
            session_id=request.session_id,
            visitor_id=request.visitor_id,
            target_node_id=request.target_node_id
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error navigating: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
