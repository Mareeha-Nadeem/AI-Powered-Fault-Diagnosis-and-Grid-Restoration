"""Restoration planning agent; its output is a proposal, never a network mutation."""

import math

from .base import StructuredAgent
from rag.categories import (
    DISTRIBUTION_NETWORKS,
    DISTRIBUTION_RESTORATION,
    PROJECT_NETWORK,
)


class RestorationPlanningAgent(StructuredAgent):
    role = "simulated restoration planner"
    retrieval_categories = (
        DISTRIBUTION_RESTORATION,
        DISTRIBUTION_NETWORKS,
        PROJECT_NETWORK,
    )
    output_contract = (
        "Return keys proposed_action, objective, estimated_load_restoration_mw, and notes. "
        "objective and notes must each be plain strings, not arrays or objects. "
        "estimated_load_restoration_mw must be a non-negative number. "
        "proposed_action must be a JSON array of {operation: open|close, component: switch ID}. "
        "Example shape: {\"proposed_action\": [], \"objective\": \"...\", "
        "\"estimated_load_restoration_mw\": 0.0, \"notes\": \"...\"}. "
        "Never execute actions."
    )

    def analyze(self, diagnosis: dict, impact: dict, topology: dict,
                measurements: dict, validation_feedback: dict | None = None) -> dict:
        payload = {
            "diagnosis": diagnosis,
            "impact": impact,
            "topology": topology,
            "measurements": measurements,
            "validation_feedback": validation_feedback,
        }
        result = self.run(payload, f"Find safe simulated restoration options for {impact}")
        output = result["output"]
        actions = output.get("proposed_action")
        required = ("objective", "estimated_load_restoration_mw", "notes")
        if any(key not in output for key in required):
            raise RuntimeError("Restoration agent omitted required output fields")
        if not isinstance(output["objective"], str) or not isinstance(output["notes"], str):
            raise RuntimeError("Restoration objective and notes must be strings")
        if not isinstance(actions, list):
            raise RuntimeError("Restoration agent must return proposed_action as an array")
        estimated = output["estimated_load_restoration_mw"]
        if isinstance(estimated, bool) or not isinstance(estimated, (int, float)):
            raise RuntimeError("Restoration load estimate must be numeric")
        if not math.isfinite(estimated) or estimated < 0:
            raise RuntimeError("Restoration load estimate must be non-negative and finite")
        for action in actions:
            if not isinstance(action, dict) or action.get("operation") not in ("open", "close"):
                raise RuntimeError("Every proposed action must be an open/close switch operation")
            if not isinstance(action.get("component"), str) or not action["component"].strip():
                raise RuntimeError("Every proposed action must name a switch component")
        return result
