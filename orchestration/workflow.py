"""Simulation-only fault workflow with explicit ground-truth isolation."""

import logging
from collections.abc import Callable
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pandapower as pp

from agents.diagnosis import DiagnosisAgent
from agents.impact import ImpactAnalysisAgent
from agents.restoration import RestorationPlanningAgent
from agents.safety import SafetyReviewAgent
from detection.rule_engine import DetectionLimits, detect_faults
from rag.store import KnowledgeStore
from restoration.validator import (
    apply_approved_restoration,
    loads_unreachable_with_available_switches,
    validate_switch_plan,
)
from simulation.faults import inject_fault
from simulation.results import assemble_result, save_json
from simulation.runner import _unsupplied
from simulation.topology import network_topology

logger = logging.getLogger(__name__)


def _validation_failure_summary(report: dict) -> str:
    reasons = []
    if not report.get("converged"):
        error = report.get("error")
        reason = "power flow did not converge"
        if error:
            reason += f": {str(error)[:120]}"
        reasons.append(reason)

    unsupplied_loads = report.get("unsupplied_loads") or []
    if unsupplied_loads:
        preview = ", ".join(str(load) for load in unsupplied_loads[:3])
        reasons.append(
            f"{len(unsupplied_loads)} unsupplied load(s): {preview}"
        )

    violations = report.get("violations") or []
    for violation in violations[:3]:
        kind = violation.get("type", "constraint")
        if kind == "safety_review_rejected":
            reason = "Safety Review rejected the plan"
        else:
            reason = violation.get("message")
            if not reason:
                element = violation.get("element")
                reason = f"{kind} at {element}" if element else kind
                if "value" in violation and "limit" in violation:
                    reason += (
                        f" (observed {violation['value']}, "
                        f"limit {violation['limit']})"
                    )
        reasons.append(str(reason))
    if len(violations) > 3:
        reasons.append(f"{len(violations) - 3} more validation violation(s)")

    return "; ".join(reasons) if reasons else "plan did not pass validation"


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
                       limits: DetectionLimits = DetectionLimits(),
                       progress_callback: Callable[[str], None] | None = None) -> dict:
    """Run diagnosis, impact, planning and review without passing ground truth to agents."""
    if not 0 <= max_retries <= 3:
        raise ValueError("max_retries must be between zero and three")

    def report_progress(message: str) -> None:
        if progress_callback is not None:
            progress_callback(message)

    topology = network_topology(net)
    measurements = event["measurements"]
    alerts = event["alerts"]

    shared_knowledge = knowledge or KnowledgeStore()
    report_progress("Preparing shared engineering context...")
    if isinstance(shared_knowledge, KnowledgeStore):
        project_root = Path(__file__).resolve().parents[1]
        document_directories = (
            (project_root / "data" / "engineering_knowledge", "engineering"),
            (project_root / "data" / "documents", "local"),
        )
        for directory, prefix in document_directories:
            try:
                directory.mkdir(parents=True, exist_ok=True)
                shared_knowledge.ingest_directory(
                    directory, source_prefix=prefix, prune=True,
                )
            except (OSError, RuntimeError, ValueError, UnicodeError) as exc:
                logger.warning("Could not sync engineering documents from %s: %s", directory, exc)
        try:
            shared_knowledge.sync_project_network(net, limits)
        except (OSError, RuntimeError, ValueError) as exc:
            logger.warning("Could not sync project network knowledge: %s", exc)

    diagnosis_agent = diagnosis_agent or DiagnosisAgent(knowledge=shared_knowledge)
    impact_agent = impact_agent or ImpactAnalysisAgent(knowledge=shared_knowledge)
    planning_agent = planning_agent or RestorationPlanningAgent(knowledge=shared_knowledge)
    safety_agent = safety_agent or SafetyReviewAgent(knowledge=shared_knowledge)

    report_progress("Diagnosis Agent: running")
    diagnosis = diagnosis_agent.analyze(alerts, measurements, topology)
    report_progress("Diagnosis Agent: complete")
    report_progress("Impact Analysis Agent: running")
    impact = impact_agent.analyze(diagnosis["output"], measurements, topology)
    report_progress("Impact Analysis Agent: complete")

    unreachable_loads = loads_unreachable_with_available_switches(faulted_net)
    if unreachable_loads:
        preview = ", ".join(unreachable_loads[:3])
        reason = (
            "No configured switching plan can reconnect all loads to a source: "
            f"{len(unreachable_loads)} load(s) remain unreachable even with all "
            f"available line switches closed ({preview})."
        )
        report_progress(f"Restoration feasibility check: failed: {reason}")
        report_progress("Restoration Planning Agent: skipped; no feasible switching path")
        report_progress("Safety Review Agent: skipped; no candidate plan to review")
        validation, _ = validate_switch_plan(faulted_net, [], limits)
        validation["valid"] = False
        validation["violations"].append({
            "type": "unrestorable_topology",
            "element": "network",
            "message": reason,
        })
        validation["unrestorable_loads"] = unreachable_loads
        result = {
            "event_id": event["event_id"],
            "diagnosis": diagnosis,
            "impact_analysis": impact,
            "restoration_plan": {
                "status": "skipped",
                "reason": reason,
                "references": [],
                "knowledge_status": "not_run",
            },
            "safety_review": {
                "status": "skipped",
                "reason": "No feasible restoration proposal existed to review.",
            },
            "validation": validation,
            "planning_attempts": 0,
            "restoration_time_steps": None,
            "agent_latency_seconds": {
                "diagnosis": diagnosis.get("latency_seconds"),
                "impact_analysis": impact.get("latency_seconds"),
                "restoration_planning": None,
                "safety_review": None,
            },
            "awaiting_human_approval": False,
            "simulation_only": True,
        }
        save_json(result)
        return result

    feedback = None
    validation = None
    safety_review = None
    plan = None
    attempts = max_retries + 1
    for attempt in range(attempts):
        attempt_label = f"attempt {attempt + 1}/{attempts}"
        report_progress(
            f"Restoration Planning Agent: running ({attempt_label}; "
            "waiting for model response)"
        )
        planning = planning_agent.analyze(
            diagnosis["output"], impact["output"], topology, measurements,
            validation_feedback=feedback,
        )
        plan = planning["output"]
        report_progress(f"Restoration Planning Agent: complete ({attempt_label})")
        report_progress(
            f"Safety Review Agent: running ({attempt_label}; "
            "waiting for model response)"
        )
        safety_review = safety_agent.analyze(
            plan, diagnosis["output"], impact["output"], topology, measurements,
        )
        report_progress(f"Safety Review Agent: complete ({attempt_label})")
        report_progress(f"Deterministic Pandapower validation: running ({attempt_label})")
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
            report_progress(f"Deterministic validation: passed ({attempt_label})")
            break
        failure_summary = _validation_failure_summary(validation)
        report_progress(
            f"Deterministic validation: failed ({attempt_label}): "
            f"{failure_summary}; revising plan"
        )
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
        "restoration_plan": {
            **plan,
            "references": planning.get("references", []),
            "knowledge_status": planning.get("knowledge_status", "unknown"),
        },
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
