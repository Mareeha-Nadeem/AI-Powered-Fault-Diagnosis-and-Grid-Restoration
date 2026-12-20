"""Diagnosis agent for probable fault classification and localization."""

import math

from .base import StructuredAgent


class DiagnosisAgent(StructuredAgent):
    role = "fault diagnosis engineer"
    output_contract = (
        "Return keys diagnosis, suspected_component, location, confidence, reasoning, "
        "and evidence. Confidence must be a number from 0 to 1; evidence must be a list."
    )

    def analyze(self, alerts: list[dict], measurements: dict, topology: dict) -> dict:
        payload = {"alerts": alerts, "measurements": measurements, "topology": topology}
        result = self.run(payload, f"Diagnose these electrical alerts: {alerts}")
        output = result["output"]
        required = ("diagnosis", "suspected_component", "location", "confidence",
                    "reasoning", "evidence")
        if any(key not in output for key in required):
            raise RuntimeError("Diagnosis agent omitted required output fields")
        if not all(isinstance(output[key], str) for key in
                   ("diagnosis", "suspected_component", "location", "reasoning")):
            raise RuntimeError("Diagnosis text fields must be strings")
        confidence = output["confidence"]
        if isinstance(confidence, bool) or not isinstance(confidence, (float, int)) or (
            not math.isfinite(confidence) or not 0 <= confidence <= 1
        ):
            raise RuntimeError("Diagnosis confidence must be between zero and one")
        if not isinstance(output["evidence"], list):
            raise RuntimeError("Diagnosis evidence must be a list")
        return result
