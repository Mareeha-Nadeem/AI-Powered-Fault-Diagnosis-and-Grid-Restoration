"""Diagnosis agent for probable fault classification and localization."""

import json
import math

from .base import StructuredAgent
from rag.categories import ELECTRICAL_FUNDAMENTALS, PROTECTION_FAULT_ANALYSIS


class DiagnosisAgent(StructuredAgent):
    role = "fault diagnosis engineer"
    retrieval_categories = (
        PROTECTION_FAULT_ANALYSIS,
        ELECTRICAL_FUNDAMENTALS,
    )
    output_contract = (
        "Return keys diagnosis, suspected_component, location, confidence, reasoning, "
        "and evidence. diagnosis, suspected_component, location, and reasoning must each "
        "be a plain JSON string, not an array or object; use \"unknown\" if the component "
        "or location is unavailable. Confidence must be a number from 0 to 1; evidence "
        "must be an array. Example: "
        "{\"diagnosis\": \"possible_line_outage\", \"suspected_component\": \"L8\", "
        "\"location\": \"BUS08\", \"confidence\": 0.5, \"reasoning\": \"...\", "
        "\"evidence\": []}."
    )

    def analyze(self, alerts: list[dict], measurements: dict, topology: dict) -> dict:
        payload = {"alerts": alerts, "measurements": measurements, "topology": topology}
        result = self.run(payload, f"Diagnose these electrical alerts: {alerts}")
        output = result["output"]
        required = ("diagnosis", "suspected_component", "location", "confidence",
                    "reasoning", "evidence")
        if any(key not in output for key in required):
            raise RuntimeError("Diagnosis agent omitted required output fields")
        for key in ("diagnosis", "suspected_component", "location", "reasoning"):
            value = output[key]
            if isinstance(value, str):
                continue
            if isinstance(value, list) and key != "suspected_component" and all(
                isinstance(item, str) for item in value
            ):
                output[key] = "\n".join(item for item in value if item.strip())
            elif isinstance(value, (list, dict)):
                output[key] = json.dumps(
                    value, ensure_ascii=False, sort_keys=True
                )
            else:
                raise RuntimeError(
                    f"Diagnosis field '{key}' must be a string; "
                    f"got {type(value).__name__}"
                )
        confidence = output["confidence"]
        if isinstance(confidence, bool) or not isinstance(confidence, (float, int)) or (
            not math.isfinite(confidence) or not 0 <= confidence <= 1
        ):
            raise RuntimeError("Diagnosis confidence must be between zero and one")
        if not isinstance(output["evidence"], list):
            raise RuntimeError("Diagnosis evidence must be a list")
        return result
