from typing import Optional, Dict, Any, List
import random

from app.flows.flow_loader import FlowLoader
from app.schemas.schemas import (
    NodeResponseSchema,
    CTASchema,
    OptionSchema,
    TrustSignalSchema
)
from app.core.logging import logger


class ConversationEngine:
    """
    Core deterministic node-based conversation engine.
    Resolves nodes, validates transitions, injects trust signals.
    """

    def __init__(self, flow_loader: FlowLoader):
        self.flow = flow_loader

    def resolve_node(
        self,
        node_id: str,
        exchange_count: int = 0,
        current_path: Optional[str] = None,
        visitor_name: Optional[str] = None,
        force_trust_signal: bool = False
    ) -> NodeResponseSchema:
        """Resolve a node ID into a full structured response."""

        node = self.flow.get_node(node_id)

        if not node:
            logger.error(
                f"Node not found: {node_id}"
            )
            return self._error_node(node_id)

        message = self._render_message(
            node.get("message", ""),
            visitor_name=visitor_name
        )

        options = [
            OptionSchema(
                id=o["id"],
                label=o["label"],
                next=o.get("next")
            )
            for o in node.get("options", [])
            if "id" in o and "label" in o
        ]

        ctas = [
            CTASchema(
                id=c["id"],
                label=c["label"],
                link=c["link"],
                trigger_lead=c.get(
                    "trigger_lead",
                    False
                )
            )
            for c in node.get("ctas", [])
            if all(
                key in c
                for key in ["id", "label", "link"]
            )
        ]

        followup_options = [
            OptionSchema(
                id=o["id"],
                label=o["label"],
                next=o.get("next")
            )
            for o in node.get("followup_options", [])
            if "id" in o and "label" in o
        ]

        trust_signal = None

        if (
            force_trust_signal or
            self._should_inject_trust_signal(
                exchange_count,
                current_path
            )
        ):
            trust_signal = self._get_trust_signal(
                exchange_count,
                current_path
            )

        metadata = node.get("metadata", {})

        return NodeResponseSchema(
            node_id=node_id,
            message=message,
            options=options,
            ctas=ctas,
            followup_options=followup_options,
            show_lead_form=node.get(
                "show_lead_form",
                False
            ),
            lead_form_fields=node.get(
                "lead_form_fields",
                []
            ),
            trust_signal=trust_signal,
            metadata=metadata
        )

    def resolve_transition(
        self,
        current_node_id: str,
        option_id: str
    ) -> Optional[str]:
        """
        Given current node and selected option,
        return the next node ID.
        Returns None if transition is invalid.
        """

        node = self.flow.get_node(current_node_id)

        if not node:
            logger.error(
                f"Cannot resolve transition: "
                f"node '{current_node_id}' not found"
            )
            return None

        for option in node.get("options", []):

            if option.get("id") == option_id:
                return option.get("next")

        for option in node.get("followup_options", []):

            if option.get("id") == option_id:
                return option.get("next")

        logger.warning(
            f"Option '{option_id}' not found "
            f"in node '{current_node_id}'"
        )

        return None

    def validate_option(
        self,
        node_id: str,
        option_id: str
    ) -> bool:
        """Validate that an option exists in a node."""

        node = self.flow.get_node(node_id)

        if not node:
            return False

        all_options = (
            node.get("options", []) +
            node.get("followup_options", [])
        )

        return any(
            o.get("id") == option_id
            for o in all_options
        )

    def validate_cta(
        self,
        node_id: str,
        cta_id: str
    ) -> Optional[Dict[str, Any]]:
        """Validate a CTA belongs to a node and return it."""

        node = self.flow.get_node(node_id)

        if not node:
            return None

        for cta in node.get("ctas", []):

            if cta.get("id") == cta_id:
                return cta

        return None

    def get_inactivity_prompt(
        self,
        session_exchange_count: int
    ) -> str:
        """Return a contextual inactivity recovery prompt."""

        prompts = self.flow.get_inactivity_prompts()

        if not prompts:
            return (
                "Still there? "
                "We're here to help."
            )

        idx = (
            session_exchange_count %
            len(prompts)
        )

        return prompts[idx]

    def get_service_context_prompt(
        self,
        service_slug: str
    ) -> Optional[str]:
        """Return a re-engagement prompt for a visited service page."""

        prompts = self.flow.get_service_context_prompts()

        return prompts.get(service_slug)

    def get_returning_visitor_greeting(
        self,
        last_path: Optional[str],
        last_service: Optional[str],
        last_node_id: Optional[str]
    ) -> Optional[str]:
        """
        Generate personalized greeting
        for returning visitor.
        """

        if last_service:

            service_labels = {
                "mobile_app": "Mobile App Development",
                "web_saas": "Web App / SaaS Development",
                "ecommerce": "E-commerce Development",
                "ai_product": "AI Product Development",
                "product_strategy": "Product Strategy",
                "growth_strategy": "Growth Strategy",
                "ui_ux_design": "UI/UX Design",
                "ux_audit": "UX Audit & Optimization",
                "technical_audit": "Technical Audit",
                "long_term_partnership": "Partnership",
                "discovery": "Product Discovery",
            }

            label = service_labels.get(
                last_service,
                last_service.replace("_", " ").title()
            )

            return (
                f"Welcome back! "
                f"Still thinking about {label}?"
            )

        if last_path:

            path_labels = {
                "A": "building a product",
                "B": "revamping your product",
                "C": "strategy and growth",
                "D": "learning about Orus Studio",
                "FAQ": "your questions",
            }

            label = path_labels.get(
                last_path,
                "our services"
            )

            return (
                f"Welcome back! "
                f"Still exploring {label}?"
            )

        return (
            "Welcome back to Orus Studio! "
            "Ready to pick up where you left off?"
        )

    def _render_message(
        self,
        message: str,
        visitor_name: Optional[str] = None
    ) -> str:
        """Apply dynamic template substitutions."""

        if visitor_name:
            message = message.replace(
                "{name}",
                visitor_name
            )

        return message

    def _should_inject_trust_signal(
        self,
        exchange_count: int,
        current_path: Optional[str]
    ) -> bool:
        """
        Determine whether a trust signal
        should be injected.
        """

        signals = self.flow.get_trust_signals()

        for signal in signals:

            trigger = signal.get(
                "trigger_after_exchanges",
                99
            )

            applicable = signal.get(
                "applicable_paths",
                []
            )

            if exchange_count == trigger:

                if (
                    not applicable or
                    current_path in applicable
                ):
                    return True

        return False

    def _get_trust_signal(
        self,
        exchange_count: int,
        current_path: Optional[str]
    ) -> Optional[TrustSignalSchema]:
        """
        Select the appropriate trust signal
        for this exchange.
        """

        signals = self.flow.get_trust_signals()

        eligible: List[Dict[str, Any]] = []

        for signal in signals:

            trigger = signal.get(
                "trigger_after_exchanges",
                99
            )

            applicable = signal.get(
                "applicable_paths",
                []
            )

            if exchange_count >= trigger:

                if (
                    not applicable or
                    current_path in applicable
                ):
                    eligible.append(signal)

        if not eligible:
            return None

        chosen = eligible[-1]

        return TrustSignalSchema(
            id=chosen["id"],
            message=chosen["message"]
        )

    def _error_node(
        self,
        node_id: str
    ) -> NodeResponseSchema:
        """Fallback node when requested node doesn't exist."""

        logger.warning(
            f"Returning fallback error node "
            f"for missing node '{node_id}'"
        )

        return NodeResponseSchema(
            node_id="error",
            message=(
                "Something went wrong on our end. "
                "Let's start fresh."
            ),
            options=[
                OptionSchema(
                    id="opt_restart",
                    label="Start Over",
                    next="start"
                )
            ],
            ctas=[],
            metadata={
                "error": True,
                "requested_node": node_id
            }
        )