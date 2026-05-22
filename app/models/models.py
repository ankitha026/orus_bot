from sqlalchemy import (
    Column,
    String,
    Integer,
    Boolean,
    DateTime,
    Text,
    JSON,
    ForeignKey,
    Enum,
)

from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

import enum
import uuid

from app.db.database import Base


def gen_uuid():
    return str(uuid.uuid4())


class AnalyticsEventType(str, enum.Enum):
    NODE_VISIT = "node_visit"
    OPTION_CLICK = "option_click"
    CTA_CLICK = "cta_click"
    DROP_OFF = "drop_off"
    LEAD_SUBMIT = "lead_submit"
    PAGE_VIEW = "page_view"
    INACTIVITY = "inactivity"


class VisitorModel(Base):
    __tablename__ = "visitors"

    id = Column(String(36), primary_key=True, default=gen_uuid)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    visit_count = Column(
        Integer,
        default=1,
        nullable=False
    )

    last_visited_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True
    )

    last_path = Column(
        String(50),
        nullable=True
    )

    last_service = Column(
        String(100),
        nullable=True
    )

    last_node_id = Column(
        String(100),
        nullable=True
    )

    pages_visited = Column(
        JSON,
        default=list,
        nullable=False
    )

    is_lead = Column(
        Boolean,
        default=False,
        nullable=False,
        index=True
    )

    sessions = relationship(
        "SessionModel",
        back_populates="visitor",
        cascade="all, delete-orphan",
        lazy="selectin"
    )

    leads = relationship(
        "LeadModel",
        back_populates="visitor",
        cascade="all, delete-orphan",
        lazy="selectin"
    )


class SessionModel(Base):
    __tablename__ = "sessions"

    id = Column(String(36), primary_key=True, default=gen_uuid)

    visitor_id = Column(
        String(36),
        ForeignKey("visitors.id"),
        nullable=False,
        index=True
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    last_active_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True
    )

    expires_at = Column(
        DateTime(timezone=True),
        nullable=True
    )

    current_node_id = Column(
        String(100),
        default="start",
        nullable=False,
        index=True
    )

    current_path = Column(
        String(50),
        nullable=True
    )

    selected_services = Column(
        JSON,
        default=list,
        nullable=False
    )

    conversation_history = Column(
        JSON,
        default=list,
        nullable=False
    )

    exchange_count = Column(
        Integer,
        default=0,
        nullable=False
    )

    is_active = Column(
        Boolean,
        default=True,
        nullable=False,
        index=True
    )

    lead_submitted = Column(
        Boolean,
        default=False,
        nullable=False
    )

    meta = Column(
        JSON,
        default=dict,
        nullable=False
    )

    visitor = relationship(
        "VisitorModel",
        back_populates="sessions",
        lazy="selectin"
    )

    analytics_events = relationship(
        "AnalyticsEventModel",
        back_populates="session",
        cascade="all, delete-orphan",
        lazy="selectin"
    )


class LeadModel(Base):
    __tablename__ = "leads"

    id = Column(String(36), primary_key=True, default=gen_uuid)

    visitor_id = Column(
        String(36),
        ForeignKey("visitors.id"),
        nullable=False,
        index=True
    )

    session_id = Column(
        String(36),
        ForeignKey("sessions.id"),
        nullable=True,
        index=True
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True
    )

    name = Column(
        String(255),
        nullable=False
    )

    phone = Column(
        String(20),
        nullable=False
    )

    description = Column(
        Text,
        nullable=True
    )

    trigger_node = Column(
        String(100),
        nullable=True
    )

    trigger_cta = Column(
        String(100),
        nullable=True
    )

    selected_path = Column(
        String(50),
        nullable=True
    )

    selected_services = Column(
        JSON,
        default=list,
        nullable=False
    )

    contact_intent = Column(
        String(100),
        nullable=True
    )

    status = Column(
        String(50),
        default="new",
        nullable=False,
        index=True
    )

    visitor = relationship(
        "VisitorModel",
        back_populates="leads",
        lazy="selectin"
    )


class AnalyticsEventModel(Base):
    __tablename__ = "analytics_events"

    id = Column(String(36), primary_key=True, default=gen_uuid)

    session_id = Column(
        String(36),
        ForeignKey("sessions.id"),
        nullable=False,
        index=True
    )

    visitor_id = Column(
        String(36),
        nullable=False,
        index=True
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True
    )

    event_type = Column(
        Enum(AnalyticsEventType,native_enum=False),
        nullable=False,
        index=True
    )

    node_id = Column(
        String(100),
        nullable=True,
        index=True
    )

    option_id = Column(
        String(100),
        nullable=True
    )

    cta_id = Column(
        String(100),
        nullable=True
    )

    path = Column(
        String(50),
        nullable=True
    )

    service = Column(
        String(100),
        nullable=True
    )

    page_url = Column(
        String(500),
        nullable=True
    )

    meta = Column(
        JSON,
        default=dict,
        nullable=False
    )

    session = relationship(
        "SessionModel",
        back_populates="analytics_events",
        lazy="selectin"
    )