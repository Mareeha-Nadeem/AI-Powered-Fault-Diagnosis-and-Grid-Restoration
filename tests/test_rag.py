import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest

from agents.diagnosis import DiagnosisAgent
from agents.impact import ImpactAnalysisAgent
from agents.restoration import RestorationPlanningAgent
from agents.safety import SafetyReviewAgent
from detection.rule_engine import DetectionLimits
from grid_stub.build_grid import build_grid
from rag.categories import (
    DISTRIBUTION_NETWORKS,
    DISTRIBUTION_RESTORATION,
    ELECTRICAL_FUNDAMENTALS,
    PROJECT_NETWORK,
    PROTECTION_FAULT_ANALYSIS,
    SAFETY_OPERATING_CONSTRAINTS,
)
from rag.project import project_network_snapshot
from rag.store import FeatureHashEmbeddingClient, KnowledgeStore
from simulation.scenarios import SCENARIOS


class RecordingEmbeddingClient(FeatureHashEmbeddingClient):
    def __init__(self):
        self.calls = []

    def embed(self, texts):
        self.calls.append(list(texts))
        return super().embed(texts)


class FakeChatClient:
    settings = SimpleNamespace(chat_model="mock-chat")

    def __init__(self):
        self.calls = []

    def chat_json(self, system_prompt, user_prompt):
        self.calls.append((system_prompt, json.loads(user_prompt)))
        return {"analysis": "mocked"}


class WorkflowChatClient(FakeChatClient):
    def chat_json(self, system_prompt, user_prompt):
        self.calls.append((system_prompt, json.loads(user_prompt)))
        if "fault diagnosis engineer" in system_prompt:
            return {
                "diagnosis": "possible_line_outage",
                "suspected_component": "unknown",
                "location": "unknown",
                "confidence": 0.5,
                "reasoning": "Mocked response.",
                "evidence": [],
            }
        if "distribution-grid impact analyst" in system_prompt:
            return {
                "affected_buses": [],
                "interrupted_loads": [],
                "affected_feeders": [],
                "estimated_unserved_power_mw": 0,
                "severity": "unknown",
                "reasoning": "Mocked response.",
            }
        if "simulated restoration planner" in system_prompt:
            return {
                "proposed_action": [
                    {"operation": "close", "component": "SW_TIE3_A"},
                    {"operation": "close", "component": "SW_TIE3_B"},
                ],
                "objective": "Mocked plan.",
                "estimated_load_restoration_mw": 0,
                "notes": "Mocked response.",
            }
        return {
            "approved": True,
            "warnings": [],
            "assumptions": [],
            "reasoning": "Mocked response.",
        }


def test_chunking_preserves_overlap_and_bounds_chunk_size():
    chunks = KnowledgeStore._chunks("x" * 3000)

    assert len(chunks) == 3
    assert all(len(chunk) <= KnowledgeStore.CHUNK_SIZE for chunk in chunks)
    assert chunks[0][-KnowledgeStore.CHUNK_OVERLAP:] == chunks[1][:KnowledgeStore.CHUNK_OVERLAP]


def test_markdown_metadata_category_filter_and_duplicate_update_delete(tmp_path):
    embedder = RecordingEmbeddingClient()
    store = KnowledgeStore(tmp_path / "knowledge.sqlite3", client=embedder)
    path = tmp_path / "relay.md"
    path.write_text(
        """---
title: "Overcurrent relay reference"
source_url: "https://example.test/relay"
author: "Grid Engineering Group"
organization: "Grid Engineering Group"
category: "protection_fault_analysis"
---
Overcurrent relay protection detects a fault current and supports isolation.
""",
        encoding="utf-8",
    )

    source = "local/relay.md"
    assert store.ingest_file(path, source) == 1
    assert store.document_count() == 1
    assert store.chunk_count() == 1
    initial_embed_calls = len(embedder.calls)

    result = store.retrieve(
        "overcurrent relay fault", categories=[PROTECTION_FAULT_ANALYSIS]
    )
    assert result[0]["source"] == source
    assert result[0]["title"] == "Overcurrent relay reference"
    assert result[0]["source_url"] == "https://example.test/relay"
    assert result[0]["author"] == "Grid Engineering Group"
    assert result[0]["category"] == PROTECTION_FAULT_ANALYSIS
    assert store.retrieve("overcurrent relay fault", categories=[DISTRIBUTION_NETWORKS]) == []

    initial_embed_calls = len(embedder.calls)
    assert store.ingest_file(path, source) == 1
    assert len(embedder.calls) == initial_embed_calls

    path.write_text(
        path.read_text(encoding="utf-8").replace("fault current", "line current"),
        encoding="utf-8",
    )
    assert store.ingest_file(path, source) == 1
    assert len(embedder.calls) == initial_embed_calls + 1
    assert store.remove_document(source) is True
    assert store.document_count() == 0
    assert store.chunk_count() == 0
    assert store.remove_document(source) is False


def test_directory_ingestion_handles_text_markdown_csv_json_and_prunes(tmp_path):
    directory = tmp_path / "documents"
    directory.mkdir()
    (directory / "fundamentals.txt").write_text(
        "Voltage current and power", encoding="utf-8"
    )
    (directory / "network.md").write_text(
        "---\ntitle: Network reference\ncategory: distribution_networks\n---\n"
        "Bus and feeder topology.",
        encoding="utf-8",
    )
    (directory / "limits.csv").write_text(
        "equipment,rating\nline,0.4 kA\n", encoding="utf-8"
    )
    (directory / "reference.json").write_text(
        json.dumps({"title": "Protection note", "category": PROTECTION_FAULT_ANALYSIS,
                    "content": "Relay and fault protection."}),
        encoding="utf-8",
    )
    store = KnowledgeStore(
        tmp_path / "knowledge.sqlite3", client=FeatureHashEmbeddingClient()
    )

    indexed = store.ingest_directory(directory, source_prefix="local", prune=True)
    assert indexed["documents"] == 4
    assert store.document_count() == 4
    assert store.chunk_count() == 4

    (directory / "limits.csv").unlink()
    refreshed = store.ingest_directory(directory, source_prefix="local", prune=True)
    assert refreshed["removed"] == 1
    assert store.document_count() == 3


def test_pdf_extraction_preserves_document_metadata_and_page_numbers(tmp_path):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    path = tmp_path / "relay.pdf"
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    font = DictionaryObject()
    font.update({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    font_reference = writer._add_object(font)
    resources = DictionaryObject()
    resources[NameObject("/Font")] = DictionaryObject({
        NameObject("/F1"): font_reference,
    })
    page[NameObject("/Resources")] = resources
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 10 100 Td (fault current relay protection) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)
    writer.add_metadata({"/Title": "Relay Reference", "/Author": "Grid Research Group"})
    with path.open("wb") as stream:
        writer.write(stream)

    store = KnowledgeStore(
        tmp_path / "knowledge.sqlite3", client=FeatureHashEmbeddingClient()
    )
    assert store.ingest_file(
        path,
        "local/relay.pdf",
        {"category": PROTECTION_FAULT_ANALYSIS},
    ) == 1
    result = store.retrieve(
        "fault current relay", categories=[PROTECTION_FAULT_ANALYSIS]
    )
    assert result[0]["title"] == "Relay Reference"
    assert result[0]["author"] == "Grid Research Group"
    assert result[0]["filename"] == "relay.pdf"
    assert result[0]["page_number"] == 1
    assert "fault current relay" in result[0]["content"]


def test_similarity_threshold_and_empty_results(tmp_path):
    store = KnowledgeStore(
        tmp_path / "knowledge.sqlite3", client=FeatureHashEmbeddingClient()
    )
    store.ingest_text(
        "fundamentals.md",
        "Voltage current and active electric power.",
        {"category": ELECTRICAL_FUNDAMENTALS},
    )
    store.ingest_text(
        "power.md",
        "Voltage current and power flow in a distribution network.",
        {"category": ELECTRICAL_FUNDAMENTALS},
    )

    assert store.retrieve("   ") == []
    assert store.retrieve("???", similarity_threshold=0) == []
    assert store.retrieve("voltage current", similarity_threshold=0.3)
    assert len(store.retrieve("voltage current", top_k=1)) == 1
    assert store.retrieve("quantum banana", similarity_threshold=0.99) == []


def test_project_snapshot_uses_network_values_and_refreshes_idempotently(tmp_path):
    network = build_grid()
    limits = DetectionLimits(voltage_min_pu=0.88)
    snapshot = project_network_snapshot(network, limits, SCENARIOS)

    assert len(snapshot["buses"]) == len(network.bus)
    assert snapshot["buses"][0]["id"] == "BUS01"
    assert snapshot["lines"][0]["r_ohm_per_km"] == float(
        network.line.iloc[0]["r_ohm_per_km"]
    )
    assert snapshot["transformers"][0]["id"] == "TR1"
    assert snapshot["loads"][0]["id"] == "LD1"
    assert snapshot["loads"][0]["priority"] is None
    assert snapshot["configured_operating_limits"]["voltage_min_pu"] == 0.88
    assert snapshot["restoration_validation_constraints"]["radial_topology_required"]
    assert snapshot["restoration_validation_constraints"]["maximum_switch_operations"] == 20
    assert snapshot["available_simulation_scenarios"] == sorted(SCENARIOS)
    assert snapshot["topology_summary"]["normally_open_lines"]

    embedder = RecordingEmbeddingClient()
    store = KnowledgeStore(tmp_path / "knowledge.sqlite3", client=embedder)
    first_count = store.sync_project_network(network, limits)
    call_count = len(embedder.calls)
    assert first_count > 0
    assert store.sync_project_network(network, limits) == first_count
    assert len(embedder.calls) == call_count

    network.bus.at[0, "vn_kv"] = 13.0
    store.sync_project_network(network, limits)
    assert len(embedder.calls) == call_count + 1
    project_refs = store.retrieve(
        "BUS01 vn_kv", categories=[PROJECT_NETWORK]
    )
    assert project_refs
    assert "13.0" in project_refs[0]["content"]


def test_each_agent_retrieves_only_its_engineering_categories(tmp_path):
    store = KnowledgeStore(
        tmp_path / "knowledge.sqlite3", client=FeatureHashEmbeddingClient()
    )
    repository_root = Path(__file__).resolve().parents[1]
    documents = store.ingest_directory(
        repository_root / "data" / "engineering_knowledge",
        source_prefix="engineering",
        prune=True,
    )
    store.sync_project_network(build_grid(), DetectionLimits(), SCENARIOS)
    assert documents["documents"] == 5
    assert store.document_count() == 6
    assert store.chunk_count() > store.document_count()

    cases = (
        (
            DiagnosisAgent,
            {PROTECTION_FAULT_ANALYSIS, ELECTRICAL_FUNDAMENTALS},
            "short circuit overcurrent relay fault current",
        ),
        (
            ImpactAnalysisAgent,
            {DISTRIBUTION_NETWORKS, ELECTRICAL_FUNDAMENTALS, PROJECT_NETWORK},
            "distribution feeder bus loads topology voltage",
        ),
        (
            RestorationPlanningAgent,
            {DISTRIBUTION_RESTORATION, DISTRIBUTION_NETWORKS, PROJECT_NETWORK},
            "tie switch feeder restoration unsupplied connectivity",
        ),
        (
            SafetyReviewAgent,
            {SAFETY_OPERATING_CONSTRAINTS, PROTECTION_FAULT_ANALYSIS, PROJECT_NETWORK},
            "line current rating switch safety transformer loading protection",
        ),
    )
    for agent_type, expected, query in cases:
        client = FakeChatClient()
        result = agent_type(client=client, knowledge=store).run(
            {"measurements": {"converged": True}},
            query,
        )
        retrieved_categories = {reference["category"] for reference in result["references"]}
        assert retrieved_categories
        assert retrieved_categories <= expected
        assert all(reference["title"] for reference in result["references"])
        assert all(reference["source"] for reference in result["references"])
        assert client.calls[0][1]["retrieval_status"] == "available"
        assert "measurements" in client.calls[0][1]["input"]
        prompt_categories = {
            reference["category"]
            for reference in client.calls[0][1]["retrieved_references"]
        }
        assert prompt_categories == retrieved_categories
        if agent_type is RestorationPlanningAgent:
            system_prompt = client.calls[0][0]
            assert "objective and notes must each be plain strings" in system_prompt
            assert "estimated_load_restoration_mw must be a non-negative number" in system_prompt
            assert '"notes": "..."' in system_prompt


@pytest.mark.parametrize(
    ("reasoning", "expected_reasoning"),
    [
        (
            ["The feeder is overloaded.", "The transfer is unsafe."],
            "The feeder is overloaded.\nThe transfer is unsafe.",
        ),
        (
            {"summary": "The transfer is unsafe."},
            '{"summary": "The transfer is unsafe."}',
        ),
    ],
)
def test_safety_review_normalizes_structured_reasoning_from_http_response(
    monkeypatch, reasoning, expected_reasoning
):
    import agents.client as llm_client
    from agents.config import AgentSettings

    class EmptyKnowledge:
        def retrieve(self, query, categories=None):
            return []

    requests = []

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        response_body = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "approved": False,
                        "warnings": ["Check the tie-switch rating."],
                        "assumptions": ["The faulted section remains isolated."],
                        "reasoning": reasoning,
                    }),
                },
            }],
        }
        return BytesIO(json.dumps(response_body).encode("utf-8"))

    monkeypatch.setattr(llm_client, "urlopen", fake_urlopen)
    client = llm_client.OpenAICompatibleClient(AgentSettings(
        api_key="local-test-key",
        base_url="https://mocked.local/v1",
        chat_model="mock-chat",
        embedding_model="mock-embedding",
    ))
    result = SafetyReviewAgent(client=client, knowledge=EmptyKnowledge()).analyze(
        plan={},
        diagnosis={},
        impact={},
        topology={},
        measurements={},
    )

    request, timeout = requests[0]
    request_payload = json.loads(request.data.decode("utf-8"))
    assert request.full_url == "https://mocked.local/v1/chat/completions"
    assert request_payload["model"] == "mock-chat"
    assert request_payload["response_format"] == {"type": "json_object"}
    assert "reasoning must be one plain string" in request_payload["messages"][0]["content"]
    assert result["output"]["reasoning"] == expected_reasoning
    assert timeout == client.settings.timeout_seconds


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("diagnosis", ["possible_line_outage", "feeder fault"],
         "possible_line_outage\nfeeder fault"),
        ("suspected_component", ["L8", "L9"], '["L8", "L9"]'),
        ("location", {"bus": "BUS08"}, '{"bus": "BUS08"}'),
        ("reasoning", ["The line is open.", "The feeder is isolated."],
         "The line is open.\nThe feeder is isolated."),
    ],
)
def test_diagnosis_normalizes_structured_text_fields(field, value, expected):
    class DiagnosisClient(FakeChatClient):
        def chat_json(self, system_prompt, user_prompt):
            self.calls.append((system_prompt, json.loads(user_prompt)))
            return {
                "diagnosis": "possible_line_outage",
                "suspected_component": "L8",
                "location": "BUS08",
                "confidence": 0.8,
                "reasoning": "The line is open.",
                "evidence": [],
                field: value,
            }

    class EmptyKnowledge:
        def retrieve(self, query, categories=None):
            return []

    client = DiagnosisClient()
    result = DiagnosisAgent(client=client, knowledge=EmptyKnowledge()).analyze(
        alerts=[],
        measurements={},
        topology={},
    )

    assert result["output"][field] == expected
    assert "must each be a plain JSON string" in client.calls[0][0]
    assert '"evidence": []' in client.calls[0][0]


def test_diagnosis_reports_type_of_invalid_scalar_text_field():
    class DiagnosisClient(FakeChatClient):
        def chat_json(self, system_prompt, user_prompt):
            self.calls.append((system_prompt, json.loads(user_prompt)))
            return {
                "diagnosis": "possible_line_outage",
                "suspected_component": "L8",
                "location": "BUS08",
                "confidence": 0.8,
                "reasoning": None,
                "evidence": [],
            }

    class EmptyKnowledge:
        def retrieve(self, query, categories=None):
            return []

    with pytest.raises(RuntimeError, match="field 'reasoning'.*NoneType"):
        DiagnosisAgent(client=DiagnosisClient(), knowledge=EmptyKnowledge()).analyze(
            alerts=[],
            measurements={},
            topology={},
        )


def test_agent_reports_empty_or_failed_retrieval_without_faking_sources():
    class EmptyKnowledge:
        def retrieve(self, query, categories=None):
            return []

    class FailedKnowledge:
        def retrieve(self, query, categories=None):
            raise RuntimeError("offline")

    empty_client = FakeChatClient()
    empty = DiagnosisAgent(client=empty_client, knowledge=EmptyKnowledge()).run({}, "fault")
    assert empty["knowledge_status"] == "no_relevant_sources"
    assert empty["references"] == []
    assert empty_client.calls[0][1]["retrieved_references"] == []
    assert "do not force" in empty_client.calls[0][0]

    failed_client = FakeChatClient()
    failed = DiagnosisAgent(client=failed_client, knowledge=FailedKnowledge()).run({}, "fault")
    assert failed["knowledge_status"] == "unavailable"
    assert failed["references"] == []
    assert failed_client.calls[0][1]["retrieval_status"] == "unavailable"


def test_workflow_auto_indexes_shared_sources_and_project_network(monkeypatch, tmp_path):
    import agents.base as agent_base
    import orchestration.workflow as workflow

    clients = []

    def make_client():
        client = WorkflowChatClient()
        clients.append(client)
        return client

    monkeypatch.setattr(agent_base, "OpenAICompatibleClient", make_client)
    monkeypatch.setattr(workflow, "save_json", lambda result: None)
    network = build_grid()
    event, faulted_network = workflow.simulate_fault_event(
        network, "line_outage", "L8"
    )
    store = KnowledgeStore(
        tmp_path / "knowledge.sqlite3",
        client=FeatureHashEmbeddingClient(),
    )

    progress_events = []
    result = workflow.run_agent_workflow(
        network, event, faulted_network, knowledge=store, max_retries=0,
        progress_callback=progress_events.append,
    )

    assert result["validation"]["valid"]
    assert store.document_count() == 6
    assert store.chunk_count() > 6
    assert len(clients) == 4
    agent_results = [
        result["diagnosis"],
        result["impact_analysis"],
        result["restoration_plan"],
        result["safety_review"],
    ]
    assert all(
        agent["knowledge_status"] in {"available", "no_relevant_sources"}
        for agent in agent_results
    )
    assert any(agent["references"] for agent in agent_results)
    assert any(
        document["source"] == "project/network.json"
        for document in store.list_documents()
    )
    assert progress_events == [
        "Preparing shared engineering context...",
        "Diagnosis Agent: running",
        "Diagnosis Agent: complete",
        "Impact Analysis Agent: running",
        "Impact Analysis Agent: complete",
        "Restoration Planning Agent: running (attempt 1/1; waiting for model response)",
        "Restoration Planning Agent: complete (attempt 1/1)",
        "Safety Review Agent: running (attempt 1/1; waiting for model response)",
        "Safety Review Agent: complete (attempt 1/1)",
        "Deterministic Pandapower validation: running (attempt 1/1)",
        "Deterministic validation: passed (attempt 1/1)",
    ]
