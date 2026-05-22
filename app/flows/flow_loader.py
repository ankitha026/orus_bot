import json
from pathlib import Path
from typing import Dict, Any, Optional

from app.core.logging import logger


class FlowLoader:
    """
    Loads conversation flow and trust signal configurations from JSON files.
    Validates node integrity and transition references.
    """

    def __init__(self, flow_path: str, trust_path: str):
        self._flow_path = Path(flow_path)
        self._trust_path = Path(trust_path)

        self._nodes: Dict[str, Any] = {}
        self._trust_config: Dict[str, Any] = {}

        self._loaded = False

    def load(self):
        """Load and validate all configuration files."""

        self._load_flow()
        self._load_trust_signals()

        self._validate_required_nodes()
        self._validate_transitions()

        self._loaded = True

        logger.info(
            f"Flow loaded successfully: "
            f"{len(self._nodes)} nodes, "
            f"{len(self._trust_config.get('trust_signals', []))} trust signals"
        )

    def _load_flow(self):
        if not self._flow_path.exists():
            raise FileNotFoundError(
                f"Flow config not found: {self._flow_path}"
            )

        try:
            with open(self._flow_path, "r", encoding="utf-8") as f:
                data = json.load(f)

        except json.JSONDecodeError as e:
            raise ValueError(
                f"Invalid flow JSON format: {e}"
            ) from e

        self._nodes = data.get("nodes", {})

        if not self._nodes:
            raise ValueError(
                "Flow config has no nodes defined"
            )

    def _load_trust_signals(self):
        if not self._trust_path.exists():
            logger.warning(
                f"Trust signals config not found: {self._trust_path}"
            )

            self._trust_config = {
                "trust_signals": [],
                "inactivity_prompts": [],
                "service_context_prompts": {},
            }

            return

        try:
            with open(self._trust_path, "r", encoding="utf-8") as f:
                self._trust_config = json.load(f)

        except json.JSONDecodeError as e:
            raise ValueError(
                f"Invalid trust signals JSON format: {e}"
            ) from e

    def _validate_required_nodes(self):
        """Validate critical required nodes."""

        required_nodes = ["start"]

        missing_nodes = [
            node_id
            for node_id in required_nodes
            if node_id not in self._nodes
        ]

        if missing_nodes:
            raise ValueError(
                f"Missing required node(s): {', '.join(missing_nodes)}"
            )

    def _validate_transitions(self):
        """
        Validate all option/followup_option next references
        point to existing nodes.
        """

        errors = []

        for node_id, node in self._nodes.items():

            if not isinstance(node, dict):
                errors.append(
                    f"Node '{node_id}' must be an object"
                )
                continue

            for option in node.get("options", []):

                option_id = option.get("id", "unknown")

                next_node = option.get("next")

                if next_node and next_node not in self._nodes:
                    errors.append(
                        f"Node '{node_id}' option "
                        f"'{option_id}' references "
                        f"unknown node '{next_node}'"
                    )

            for option in node.get("followup_options", []):

                option_id = option.get("id", "unknown")

                next_node = option.get("next")

                if next_node and next_node not in self._nodes:
                    errors.append(
                        f"Node '{node_id}' followup_option "
                        f"'{option_id}' references "
                        f"unknown node '{next_node}'"
                    )

        if errors:

            for error in errors:
                logger.error(
                    f"Flow validation error: {error}"
                )

            raise ValueError(
                f"Flow validation failed with "
                f"{len(errors)} error(s)"
            )

    def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        return self._nodes.get(node_id)

    def get_all_nodes(self) -> Dict[str, Any]:
        return self._nodes

    def get_trust_signals(self):
        return self._trust_config.get(
            "trust_signals",
            []
        )

    def get_inactivity_prompts(self):
        return self._trust_config.get(
            "inactivity_prompts",
            []
        )

    def get_service_context_prompts(self):
        return self._trust_config.get(
            "service_context_prompts",
            {}
        )

    def get_inactivity_timeout(self) -> int:
        return self._trust_config.get(
            "inactivity_timeout_seconds",
            30
        )

    @property
    def is_loaded(self) -> bool:
        return self._loaded


# Singleton instance
_flow_loader: Optional[FlowLoader] = None


def get_flow_loader() -> FlowLoader:
    global _flow_loader

    if _flow_loader is None or not _flow_loader.is_loaded:
        raise RuntimeError(
            "FlowLoader not initialized. "
            "Call init_flow_loader() first."
        )

    return _flow_loader


def init_flow_loader(
    flow_path: str,
    trust_path: str
) -> FlowLoader:

    global _flow_loader

    _flow_loader = FlowLoader(
        flow_path,
        trust_path
    )

    _flow_loader.load()

    return _flow_loader