"""Focused tests for detection, agent boundaries, validation and IEEE-33 behavior."""

import pandapower as pp
import pytest

from detection.rule_engine import DetectionLimits, detect_faults
from grid_stub.build_grid import build_grid
from orchestration.workflow import (
    _validation_failure_summary,
    approve_and_apply_restoration,
    reject_restoration,
    run_agent_workflow,
    simulate_fault_event,
)
from restoration.validator import (
    apply_switch_plan,
    loads_unreachable_with_available_switches,
    validate_switch_plan,
)
from evaluation.metrics import classification_metrics
from evaluation.metrics import detection_metrics
from rag.store import KnowledgeStore
from simulation.faults import inject_fault
from simulation.runner import run_scenario
from simulation.short_circuit import run_short_circuit_study
from simulation.topology import network_topology


def test_default_network_is_ieee_33_with_realistic_measurements():
    net = build_grid()
    pp.runpp(net, numba=False)
    assert sum(net.bus.name.str.startswith("BUS")) == 33
    assert len(net.line) == 37
    assert len(net.trafo) == 1
    assert net.converged
    assert max(net.res_line.loading_percent) > 1


def test_rule_engine_detects_only_measurement_and_topology_issues():
    net = build_grid()
    topology = network_topology(net)
    measurements = {
        "converged": True,
        "bus_vm_pu": {"BUS01": 0.80},
        "line_loading_percent": {"L1": 125.0},
        "trafo_loading_percent": {"TR1": 110.0},
        "line_in_service": {"L1": False},
        "unsupplied_loads": ["LD1"],
    }
    alerts = detect_faults(measurements, topology, DetectionLimits())
    alert_types = {alert["event_type"] for alert in alerts}
    assert {
        "abnormal_voltage", "line_overload", "transformer_overload",
        "unexpected_line_outage", "load_unsupplied",
    } <= alert_types
    assert all("fault_type" not in alert for alert in alerts)


def test_fault_ground_truth_is_not_in_agent_inputs(monkeypatch):
    import orchestration.workflow as workflow

    monkeypatch.setattr(workflow, "save_json", lambda result: None)
    net = build_grid()
    event, faulted_net = simulate_fault_event(net, "line_outage", "L8")
    assert event["ground_truth"] == {
        "fault_type": "line_outage",
        "faulted_element": "L8",
    }
    assert event["measurements"]["scenario"] == "fault_event"
    assert "fault_type" not in event["measurements"]

    captured = {}

    class FakeDiagnosis:
        def analyze(self, alerts, measurements, topology):
            captured["diagnosis"] = (alerts, measurements, topology)
            return {"output": {"diagnosis": "possible_line_outage",
                               "suspected_component": "L8"}}

    class FakeImpact:
        def analyze(self, diagnosis, measurements, topology):
            captured["impact"] = (diagnosis, measurements, topology)
            return {"output": {"affected_buses": [], "interrupted_loads": []}}

    class FakePlanner:
        def analyze(self, diagnosis, impact, topology, measurements,
                    validation_feedback=None):
            captured["planner"] = (
                diagnosis, impact, topology, measurements, validation_feedback,
            )
            return {"output": {"proposed_action": [
                {"operation": "close", "component": "SW_TIE3_A"},
                {"operation": "close", "component": "SW_TIE3_B"},
            ]}}

    class FakeSafety:
        def analyze(self, plan, diagnosis, impact, topology, measurements):
            captured["safety"] = (plan, diagnosis, impact, topology, measurements)
            return {"output": {"approved": True, "warnings": []}}

    result = run_agent_workflow(
        net, event, faulted_net, knowledge=object(), max_retries=0,
        diagnosis_agent=FakeDiagnosis(),
        impact_agent=FakeImpact(),
        planning_agent=FakePlanner(),
        safety_agent=FakeSafety(),
    )
    assert result["validation"]["valid"]
    assert all(
        "fault_type" not in str(input_data) and "faulted_element" not in str(input_data)
        for input_data in captured.values()
    )
    with pytest.raises(ValueError, match="Human approval"):
        approve_and_apply_restoration(faulted_net, result, human_approved=False)
    applied = approve_and_apply_restoration(faulted_net, result, human_approved=True)
    assert applied["result"]["human_approved"] is True
    assert applied["result"]["unsupplied_loads"] == []


def test_switch_plan_validation_rejects_loop_and_does_not_mutate_input():
    net = build_grid()
    initial_status = bool(net.line.loc[32, "in_service"])
    operations = [
        {"operation": "close", "component": "SW_TIE1_A"},
        {"operation": "close", "component": "SW_TIE1_B"},
    ]
    report, candidate = validate_switch_plan(net, operations)
    assert not report["radial_topology"]
    assert not report["valid"]
    assert bool(candidate.line.loc[32, "in_service"])
    assert bool(net.line.loc[32, "in_service"]) == initial_status


def test_reachability_check_detects_source_line_outage_but_not_restorable_l8():
    source_outage = build_grid()
    inject_fault(source_outage, "line_outage", "L1")
    unreachable = loads_unreachable_with_available_switches(source_outage)
    assert len(unreachable) == 32

    downstream_outage = build_grid()
    inject_fault(downstream_outage, "line_outage", "L8")
    assert loads_unreachable_with_available_switches(downstream_outage) == []


def test_workflow_skips_llm_planning_when_switches_cannot_reconnect_loads(monkeypatch):
    import orchestration.workflow as workflow

    monkeypatch.setattr(workflow, "save_json", lambda result: None)
    net = build_grid()
    event, faulted_net = simulate_fault_event(net, "line_outage", "L1")

    class FakeDiagnosis:
        def analyze(self, alerts, measurements, topology):
            return {"output": {"diagnosis": "source-side outage"}}

    class FakeImpact:
        def analyze(self, diagnosis, measurements, topology):
            return {"output": {"affected_buses": [], "interrupted_loads": []}}

    class MustNotRun:
        def analyze(self, *args, **kwargs):
            raise AssertionError("Infeasible switching topology must skip LLM agents")

    progress = []
    result = run_agent_workflow(
        net,
        event,
        faulted_net,
        knowledge=object(),
        max_retries=2,
        diagnosis_agent=FakeDiagnosis(),
        impact_agent=FakeImpact(),
        planning_agent=MustNotRun(),
        safety_agent=MustNotRun(),
        progress_callback=progress.append,
    )

    assert result["planning_attempts"] == 0
    assert result["validation"]["valid"] is False
    assert len(result["validation"]["unrestorable_loads"]) == 32
    assert result["restoration_plan"]["status"] == "skipped"
    assert result["safety_review"]["status"] == "skipped"
    assert any("no feasible switching path" in message for message in progress)


def test_validation_failure_summary_explains_why_a_plan_needs_revision():
    summary = _validation_failure_summary({
        "converged": True,
        "unsupplied_loads": ["LD5", "LD6"],
        "violations": [
            {"type": "voltage", "element": "BUS18", "value": 0.84,
             "limit": [0.89, 1.05]},
        ],
    })

    assert "2 unsupplied load(s): LD5, LD6" in summary
    assert "voltage at BUS18" in summary
    assert "observed 0.84" in summary


def test_human_rejection_records_decision_without_applying_a_plan(monkeypatch):
    import orchestration.workflow as workflow

    saved = []
    monkeypatch.setattr(workflow, "save_json", saved.append)
    decision = reject_restoration({"event_id": "EV-TEST"})
    assert decision["decision"] == "rejected"
    assert decision["human_approved"] is False
    assert saved == [decision]


def test_transformer_overload_scenario_is_measurable(monkeypatch):
    import simulation.runner as runner

    monkeypatch.setattr(runner, "save_json", lambda result: None)
    result = run_scenario(build_grid(), "transformer_overload")
    assert result["converged"]
    assert result["trafo_loading_percent"]["TR1"] > 100


def test_time_based_profile_changes_load_and_rejects_invalid_hours():
    from simulation.scenarios import apply_scenario

    midnight = build_grid()
    evening = build_grid()
    apply_scenario(midnight, "time_based_load", {"hour": 0})
    apply_scenario(evening, "time_based_load", {"hour": 19})
    assert evening.load.scaling.mean() > midnight.load.scaling.mean()
    with pytest.raises(ValueError, match="hour"):
        apply_scenario(build_grid(), "time_based_load", {"hour": 24})


def test_short_circuit_study_uses_named_bus(monkeypatch):
    import simulation.short_circuit as short_circuit

    monkeypatch.setattr(short_circuit, "save_json", lambda result: None)
    result = run_short_circuit_study(build_grid(), "BUS18")
    assert result["study_type"] == "three_phase_short_circuit"
    assert result["bus"] == "BUS18"
    assert result["ikss_ka"] > 0
    with pytest.raises(ValueError, match="Unknown"):
        run_short_circuit_study(build_grid(), "NOT_A_BUS")


def test_breaker_trip_alert_uses_switch_measurements(monkeypatch):
    import orchestration.workflow as workflow

    monkeypatch.setattr(workflow, "save_json", lambda result: None)
    event, _ = simulate_fault_event(build_grid(), "feeder_breaker_trip", "SW_L8_A")
    assert any(
        alert["event_type"] == "unexpected_switch_open"
        and alert["affected_component"] == "SW_L8_A"
        for alert in event["alerts"]
    )
    assert not any(
        alert["event_type"] == "unexpected_line_outage"
        and alert["affected_component"] == "L8"
        for alert in event["alerts"]
    )


def test_shared_rag_store_retrieves_by_embedding(tmp_path):
    class FakeEmbeddingClient:
        def embed(self, texts):
            return [
                [float("voltage" in text.lower()), float("line" in text.lower())]
                for text in texts
            ]

    store = KnowledgeStore(tmp_path / "knowledge.sqlite3", client=FakeEmbeddingClient())
    assert store.ingest_text("voltage.md", "Voltage should remain within equipment limits.") == 1
    assert store.ingest_text("line.md", "Line thermal ratings are a safety limit.") == 1
    result = store.retrieve("voltage limit")
    assert result[0]["source"] == "voltage.md"
    assert store.document_count() == 2


def test_classification_metrics_reports_macro_f1():
    metrics = classification_metrics(
        ["line_outage", "line_outage", "transformer_overload"],
        ["line_outage", "transformer_overload", "transformer_overload"],
    )
    assert metrics["accuracy"] == pytest.approx(2 / 3, abs=0.001)
    assert metrics["sample_count"] == 3


def test_detection_metrics_reports_precision_recall_and_f1():
    metrics = detection_metrics([True, True, False], [True, False, True])
    assert metrics == {
        "precision": 0.5,
        "recall": 0.5,
        "f1": 0.5,
        "accuracy": pytest.approx(1 / 3, abs=0.001),
        "sample_count": 3,
    }


def test_openai_compatible_client_uses_configured_chat_and_embedding_endpoints(monkeypatch):
    import io
    import json

    import agents.client as llm_client
    from agents.config import AgentSettings

    responses = [
        {"choices": [{"message": {"content": "{\"ok\": true}"}}]},
        {"data": [{"index": 0, "embedding": [0.1, 0.2]}]},
    ]
    requests = []

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        return io.BytesIO(json.dumps(responses.pop(0)).encode("utf-8"))

    monkeypatch.setattr(llm_client, "urlopen", fake_urlopen)
    client = llm_client.OpenAICompatibleClient(
        AgentSettings("test-secret", "https://example.test/v1", "chat-model", "embed-model")
    )
    assert client.chat_json("system", "payload") == {"ok": True}
    assert client.embed(["query"]) == [[0.1, 0.2]]
    assert requests[0][0].full_url.endswith("/chat/completions")
    assert requests[1][0].full_url.endswith("/embeddings")
    assert requests[0][0].get_header("Authorization") == "Bearer test-secret"
    chat_payload = json.loads(requests[0][0].data.decode("utf-8"))
    assert chat_payload["response_format"] == {"type": "json_object"}
    assert "json" in " ".join(
        message["content"] for message in chat_payload["messages"]
    )


def test_openai_compatible_client_reports_response_timeout(monkeypatch):
    import agents.client as llm_client
    from agents.config import AgentSettings

    def fake_urlopen(request, timeout):
        raise TimeoutError("The read operation timed out")

    monkeypatch.setattr(llm_client, "urlopen", fake_urlopen)
    client = llm_client.OpenAICompatibleClient(
        AgentSettings(
            "test-secret",
            "https://example.test/v1",
            "chat-model",
            "embed-model",
            timeout_seconds=180,
        )
    )
    with pytest.raises(RuntimeError, match="timed out after 180 seconds"):
        client.chat_json("system json", "payload")
