from datetime import datetime
from typing import Optional, List, Any, Dict
import re

from pydantic import BaseModel, Field, field_validator


# ─── Base Config ──────────────────────────────────────────────────────────────

class StrictBaseModel(BaseModel):
    model_config = {
        "extra": "forbid"
    }


# ─── Request Schemas ──────────────────────────────────────────────────────────

class StartSessionRequest(StrictBaseModel):
    visitor_id: Optional[str] = Field(None, max_length=36)
    page_url: Optional[str] = Field(None, max_length=500)


class SelectOptionRequest(StrictBaseModel):
    session_id: str = Field(..., max_length=36)
    visitor_id: str = Field(..., max_length=36)
    option_id: str = Field(..., max_length=100)
    current_node_id: str = Field(..., max_length=100)


class SelectCTARequest(StrictBaseModel):
    session_id: str = Field(..., max_length=36)
    visitor_id: str = Field(..., max_length=36)
    cta_id: str = Field(..., max_length=100)
    current_node_id: str = Field(..., max_length=100)


class SubmitLeadRequest(StrictBaseModel):
    session_id: str = Field(..., max_length=36)
    visitor_id: str = Field(..., max_length=36)

    name: str = Field(
        ...,
        min_length=1,
        max_length=255
    )

    phone: str = Field(
        ...,
        min_length=7,
        max_length=20
    )

    description: Optional[str] = Field(
        None,
        max_length=2000
    )

    trigger_node: Optional[str] = Field(
        None,
        max_length=100
    )

    trigger_cta: Optional[str] = Field(
        None,
        max_length=100
    )

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        cleaned = re.sub(r"[\s\-\(\)\+]", "", v)

        if not cleaned.isdigit():
            raise ValueError(
                "Phone number must contain only digits"
            )

        if len(cleaned) < 7 or len(cleaned) > 15:
            raise ValueError(
                "Phone number must be between 7 and 15 digits"
            )

        return v


class PageViewRequest(StrictBaseModel):
    visitor_id: str = Field(..., max_length=36)

    session_id: Optional[str] = Field(
        None,
        max_length=36
    )

    page_url: str = Field(
        ...,
        max_length=500
    )

    page_slug: Optional[str] = Field(
        None,
        max_length=100
    )


class InactivityPingRequest(StrictBaseModel):
    session_id: str = Field(..., max_length=36)
    visitor_id: str = Field(..., max_length=36)
    current_node_id: str = Field(..., max_length=100)


class NavigateRequest(StrictBaseModel):
    session_id: str = Field(..., max_length=36)
    visitor_id: str = Field(..., max_length=36)
    target_node_id: str = Field(..., max_length=100)


# ─── Response Schemas ─────────────────────────────────────────────────────────

class CTASchema(BaseModel):
    id: str
    label: str
    link: str
    trigger_lead: bool = False


class OptionSchema(BaseModel):
    id: str
    label: str
    next: Optional[str] = None


class TrustSignalSchema(BaseModel):
    id: str
    message: str


class NodeResponseSchema(BaseModel):
    node_id: str
    message: str

    options: List[OptionSchema] = Field(
        default_factory=list
    )

    ctas: List[CTASchema] = Field(
        default_factory=list
    )

    followup_options: List[OptionSchema] = Field(
        default_factory=list
    )

    show_lead_form: bool = False

    lead_form_fields: List[str] = Field(
        default_factory=list
    )

    trust_signal: Optional[TrustSignalSchema] = None

    metadata: Dict[str, Any] = Field(
        default_factory=dict
    )


class StartSessionResponse(BaseModel):
    session_id: str
    visitor_id: str
    is_returning: bool
    greeting: Optional[str] = None
    node: NodeResponseSchema


class OptionSelectResponse(BaseModel):
    session_id: str
    node: NodeResponseSchema


class CTAResponse(BaseModel):
    session_id: str
    cta_id: str
    link: str
    trigger_lead: bool

    node: Optional[NodeResponseSchema] = None


class LeadSubmitResponse(BaseModel):
    success: bool
    lead_id: str
    node: NodeResponseSchema


class InactivityResponse(BaseModel):
    prompt: str
    should_show: bool


class PageViewResponse(BaseModel):
    acknowledged: bool
    context_prompt: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    version: str
    timestamp: datetime


# ─── Analytics Schemas ────────────────────────────────────────────────────────

class FunnelStatsSchema(BaseModel):
    node_id: str
    visits: int
    drop_offs: int
    conversion_rate: float


class AnalyticsSummaryResponse(BaseModel):
    total_sessions: int
    total_visitors: int
    total_leads: int
    total_events: int
    lead_conversion_rate: float

    top_paths: List[Dict[str, Any]] = Field(
        default_factory=list
    )

    top_services: List[Dict[str, Any]] = Field(
        default_factory=list
    )

    funnel: List[FunnelStatsSchema] = Field(
        default_factory=list
    )