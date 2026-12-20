"""Impact analysis agent for affected network components and loads."""

import math

from .base import StructuredAgent
from rag.categories import (
    DISTRIBUTION_NETWORKS,
    ELECTRICAL_FUNDAMENTALS,
    PROJECT_NETWORK,
)


class ImpactAnalysisAgent(StructuredAgent):
    role = "distribution-grid impact analyst"
    retrieval_categories = (
        DISTRIBUTION_NETWORKS,
        ELECTRICAL_FUNDAMENTALS,
        PROJECT_NETWORK,
    )
    output_contract = (
        "Return keys affected_buses, interrupted_loads, affected_feeders, "
        "estimated_unserved_power_mw, severity, and reasoning. Lists must be JSON arrays."
    )

    def analyze(self, diagnosis: dict, measurements: dict, topology: dict) -> dict:
        payload = {
            "diagnosis": diagnosis,
            "measurements": measurements,
            "topology": topology,
        }
        result = self.run(payload, f"Analyze affected loads and buses for {diagnosis}")
        output = result["output"]
        required = ("affected_buses", "interrupted_loads", "affected_feeders",
                    "estimated_unserved_power_mw", "severity", "reasoning")
        if any(key not in output for key in required):
            raise RuntimeError("Impact agent omitted required output fields")
        if not isinstance(output["affected_buses"], list) or not isinstance(
            output["interrupted_loads"], list
        ):
            raise RuntimeError("Impact component lists must be JSON arrays")
        if not isinstance(output["affected_feeders"], list):
            raise RuntimeError("Impact affected_feeders must be a JSON array")
        if not all(isinstance(item, str) for item in (
            output["severity"], output["reasoning"]
        )):
            raise RuntimeError("Impact severity and reasoning must be strings")
        unserved_mw = output["estimated_unserved_power_mw"]
        if isinstance(unserved_mw, bool) or not isinstance(unserved_mw, (int, float)):
            raise RuntimeError("Impact unserved power must be numeric")
        if not math.isfinite(unserved_mw) or unserved_mw < 0:
            raise RuntimeError("Impact unserved power must be non-negative and finite")
        return result
