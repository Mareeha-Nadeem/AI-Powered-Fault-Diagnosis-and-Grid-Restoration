"""Safety-review agent; deterministic electrical validation remains authoritative."""

import json

from .base import StructuredAgent
from rag.categories import (
    PROJECT_NETWORK,
    PROTECTION_FAULT_ANALYSIS,
    SAFETY_OPERATING_CONSTRAINTS,
)


class SafetyReviewAgent(StructuredAgent):
    role = "independent switching-plan safety reviewer"
    retrieval_categories = (
        SAFETY_OPERATING_CONSTRAINTS,
        PROTECTION_FAULT_ANALYSIS,
        PROJECT_NETWORK,
    )
    output_contract = (
        "Return keys approved, warnings, assumptions, and reasoning. approved must be boolean. "
        "warnings and assumptions must be arrays of strings; reasoning must be one plain string, "
        "not an array or object. Example: "
        "{\"approved\": false, \"warnings\": [], \"assumptions\": [], "
        "\"reasoning\": \"Explain the safety review.\"} "
        "This review cannot replace deterministic power-flow validation."
    )

    def analyze(self, plan: dict, diagnosis: dict, impact: dict,
                topology: dict, measurements: dict) -> dict:
        payload = {
            "proposed_plan": plan,
            "diagnosis": diagnosis,
            "impact": impact,
            "topology": topology,
            "measurements": measurements,
        }
        result = self.run(payload, f"Review safety constraints for this switching plan: {plan}")
        output = result["output"]
        if not all(key in output for key in ("assumptions", "reasoning")):
            raise RuntimeError("Safety review omitted assumptions or reasoning")
        if not isinstance(output.get("approved"), bool):
            raise RuntimeError("Safety review approved field must be a boolean")
        if not isinstance(output.get("warnings"), list) or not isinstance(
            output["assumptions"], list
        ):
            raise RuntimeError("Safety review warnings must be a JSON array")
        reasoning = output["reasoning"]
        if isinstance(reasoning, list) and all(isinstance(item, str) for item in reasoning):
            output["reasoning"] = "\n".join(item for item in reasoning if item.strip())
        elif isinstance(reasoning, (list, dict)):
            output["reasoning"] = json.dumps(
                reasoning, ensure_ascii=False, sort_keys=True
            )
        if not isinstance(output["reasoning"], str):
            raise RuntimeError("Safety review reasoning must be a string")
        return result
