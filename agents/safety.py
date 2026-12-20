"""Safety-review agent; deterministic electrical validation remains authoritative."""

from .base import StructuredAgent


class SafetyReviewAgent(StructuredAgent):
    role = "independent switching-plan safety reviewer"
    output_contract = (
        "Return keys approved, warnings, assumptions, and reasoning. approved must be boolean. "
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
        if not isinstance(output["reasoning"], str):
            raise RuntimeError("Safety review reasoning must be a string")
        return result
