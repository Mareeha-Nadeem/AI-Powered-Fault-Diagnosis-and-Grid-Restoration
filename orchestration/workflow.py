"""Simulation-only fault workflow with explicit ground-truth isolation."""

import logging
from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

import pandapower as pp

from agents.diagnosis import DiagnosisAgent
from agents.impact import ImpactAnalysisAgent
from agents.restoration import RestorationPlanningAgent
from agents.safety import SafetyReviewAgent
from detection.rule_engine import DetectionLimits, detect_faults
from rag.store import KnowledgeStore
from restoration.validator import apply_approved_restoration, validate_switch_plan
from simulation.faults import inject_fault
from simulation.results import assemble_result, save_json
from simulation.runner import _unsupplied
from simulation.topology import network_topology

logger = logging.getLogger(__name__)


def simulate_fault_event(net: pp.pandapowerNet, fault_type: str, element_id: str,
                         limits: DetectionLimits = DetectionLimits()) -> tuple[dict, pp.pandapowerNet]:
    """Inject a fault and return separate measurements/ground truth and the faulted copy."""
    faulted_net = deepcopy(net)
    inject_fault(faulted_net, fault_type, element_id)
    unsupplied_bus_names, unsupplied_load_names = _unsupplied(faulted_net)
    converged = False
    try:
        pp.runpp(faulted_net, numba=False)
        converged = bool(faulted_net.converged)
    except Exception as exc:
        logger.warning("Power flow did not converge for simulated fault: %s", exc)
    measurements = assemble_result(
        faulted_net, "fault_event", converged,
        unsupplied_bus_names, unsupplied_load_names,
    )
    topology = network_topology(net)
    alerts = detect_faults(measurements, topology, limits)
    event_id = f"EV-{uuid4().hex[:12].upper()}"
    event = {
        "event_id": event_id,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "measurements": measurements,
        "alerts": alerts,
        "ground_truth": {
            "fault_type": fault_type,
            "faulted_element": element_id,
        },
    }
    save_json({
        "event_id": event_id,
        "measurements": measurements,
        "alerts": alerts,
        "ground_truth": event["ground_truth"],
    })
    return event, faulted_net


def run_agent_workflow(net: pp.pandapowerNet, event: dict, faulted_net: pp.pandapowerNet,
                       *, knowledge: KnowledgeStore | None = None,
                       max_retries: int = 2,
                       diagnosis_agent: DiagnosisAgent | None = None,
                       impact_agent: ImpactAnalysisAgent | None = None,
                       planning_agent: RestorationPlanningAgent | None = None,
                       safety_agent: SafetyReviewAgent | None = None,
                       limits: DetectionLimits = DetectionLimits()) -> dict:
    """Run diagnosis, impact, planning and review without passing ground truth to agents."""
    if not 0 <= max_retries <= 3:
        raise ValueError("max_retries must be between zero and three")
    topology = network_topology(net)
    measurements = event["measurements"]
    alerts = event["alerts"]

    shared_knowledge = knowledge or KnowledgeStore()
    diagnosis_agent = diagnosis_agent or DiagnosisAgent(knowledge=shared_knowledge)
    impact_agent = impact_agent or ImpactAnalysisAgent(knowledge=shared_knowledge)
    planning_agent = planning_agent or RestorationPlanningAgent(knowledge=shared_knowledge)
    safety_agent = safety_agent or SafetyReviewAgent(knowledge=shared_knowledge)

    diagnosis = diagnosis_agent.analyze(alerts, measurements, topology)
    impact = impact_agent.analyze(diagnosis["output"], measurements, topology)

    feedback = None
    validation = None
    safety_review = None
    plan = None
    attempts = max_retries + 1
    for attempt in range(attempts):
        planning = planning_agent.analyze(
            diagnosis["output"], impact["output"], topology, measurements,
            validation_feedback=feedback,
        )
        plan = planning["output"]
        safety_review = safety_agent.analyze(
            plan, diagnosis["output"], impact["output"], topology, measurements,
        )
        try:
            validation, _ = validate_switch_plan(
                faulted_net, plan["proposed_action"], limits,
            )
        except ValueError as exc:
            validation = {
                "converged": False,
                "valid": False,
                "violations": [{"type": "invalid_switch_plan", "message": str(exc)}],
            }
        if not safety_review["output"]["approved"]:
            validation["valid"] = False
            validation["violations"].append({
                "type": "safety_review_rejected",
                "warnings": safety_review["output"].get("warnings", []),
            })
        if validation["valid"]:
            break
        feedback = {
            "attempt": attempt + 1,
            "validation": validation,
            "safety_review": safety_review["output"],
            "instruction": "Revise the proposed switch plan; do not assume failed constraints pass.",
        }

    result = {
        "event_id": event["event_id"],
        "diagnosis": diagnosis,
        "impact_analysis": impact,
        "restoration_plan": plan,
        "safety_review": safety_review,
        "validation": validation,
        "planning_attempts": attempts if not validation["valid"] else attempt + 1,
        "restoration_time_steps": (
            len(plan.get("proposed_action", [])) if validation["valid"] else None
        ),
        "agent_latency_seconds": {
            "diagnosis": diagnosis.get("latency_seconds"),
            "impact_analysis": impact.get("latency_seconds"),
            "restoration_planning": planning.get("latency_seconds"),
            "safety_review": safety_review.get("latency_seconds"),
        },
        "awaiting_human_approval": bool(validation["valid"]),
        "simulation_only": True,
    }
    save_json(result)
    return result


def approve_and_apply_restoration(faulted_net: pp.pandapowerNet,
                                  workflow_result: dict, human_approved: bool) -> dict:
    """Apply a validated plan to a fresh simulated copy after explicit human approval."""
    if human_approved is not True:
        raise ValueError("Human approval is required before restoration")
    if not workflow_result.get("validation", {}).get("valid", False):
        raise ValueError("The proposed plan has not passed deterministic validation")
    if not workflow_result.get("safety_review", {}).get("output", {}).get("approved", False):
        raise ValueError("The safety review did not approve this proposed plan")
    plan = workflow_result["restoration_plan"]["proposed_action"]
    result, restored_net = apply_approved_restoration(
        faulted_net, plan, workflow_result["validation"], approved=True,
    )
    result["event_id"] = workflow_result["event_id"]
    result["human_approved"] = True
    result["approval_timestamp"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    result["simulation_only"] = True
    save_json(result)
    return {"result": result, "network": restored_net}


def reject_restoration(workflow_result: dict) -> dict:
    """Persist an explicit human rejection without applying any switch operations."""
    if not workflow_result.get("event_id"):
        raise ValueError("A workflow event is required to record a rejection")
    decision = {
        "event_id": workflow_result["event_id"],
        "decision": "rejected",
        "human_approved": False,
        "decision_timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "simulation_only": True,
    }
    save_json(decision)
    return decision
