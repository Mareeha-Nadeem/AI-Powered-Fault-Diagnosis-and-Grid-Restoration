# AI-Powered Fault Diagnosis and Grid Restoration

AI-Powered Fault Diagnosis and Grid Restoration is a distribution-grid monitoring and restoration application. It combines pandapower electrical calculations, deterministic rule-based fault detection, optional Alibaba Cloud Model Studio agents for diagnosis and planning, and a Streamlit + Plotly dashboard.

## What is implemented

- An IEEE 33-bus distribution feeder based on pandapower's `case33bw`, with named buses, lines, loads, five normally-open tie lines, line switches, and an upstream source transformer.
- Load scenarios, line outages, transformer overload, abnormal source voltage, feeder-switch trips, and IEC 60909 three-phase short-circuit studies.
- Rule-based alerts for voltage, thermal loading, unsupplied loads, line outages, switch state, and power-flow failure. Fault type and location are kept in a separate ground-truth field and are not passed into the agent workflow.
- Four structured agents: diagnosis, impact analysis, restoration planning, and safety review. They share one local SQLite knowledge store, retrieve only role-relevant engineering categories, and return source references with their analysis.
- Independent Pandapower validation for convergence, voltage, line/transformer loading, unsupplied loads, and radial topology. A topology preflight skips planning when no available switching configuration can reconnect every load; otherwise, bounded planning retries are available.
- Explicit human approval before applying a validated plan to a temporary simulated network copy.
- JSON simulation/workflow records and evaluation helpers for classification metrics, fault localization, and load-restoration percentage.

## Windows setup

Use Python 3.11 from the repository root. These commands work in Command Prompt and PowerShell without activating the virtual environment:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Create `.env` only if it does not already exist:

```cmd
if not exist .env copy .env.example .env
```

In PowerShell, use `if (!(Test-Path .env)) { Copy-Item .env.example .env }`.
Edit it with `notepad .env` if you want to configure Alibaba Cloud Model Studio.

The dashboard, deterministic detection, local document indexing, and local RAG retrieval work without an API key. To enable agent analysis, configure your Alibaba Cloud Model Studio API key and workspace-specific OpenAI-compatible endpoint in the ignored local `.env` file. See the [Model Studio OpenAI-compatible API guide](https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope):

```dotenv
LLM_BASE_URL=https://{workspace-id}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1
LLM_API_KEY=your-model-studio-api-key
LLM_MODEL=deepseek-v4.1-flash-1214
LLM_EMBEDDING_MODEL=text-embedding-v3
LLM_TIMEOUT_SECONDS=180
```

The workspace endpoint uses the OpenAI-compatible `/chat/completions` route. `LLM_TIMEOUT_SECONDS` sets how long the client waits for a response; the default is 180 seconds for slower model responses. Keep the API key only in `.env`; do not commit it. The default RAG embedder remains local feature hashing (tokens and bigrams), so opening the dashboard or indexing documents does not send them to a service. `LLM_EMBEDDING_MODEL` is used only if you opt into remote embeddings with `RAG_EMBEDDING_PROVIDER=api`; remote embedding requests send document chunks and retrieval queries to the configured provider. When you run AI analysis, its selected measurement context and retrieved excerpts are sent to the chat provider.

### Shared engineering knowledge base

The five source-attributed reference notes in `data/engineering_knowledge` cover:

1. Electrical fundamentals and pandapower units.
2. Distribution-network elements and topology.
3. Protection systems and short-circuit analysis.
4. Distribution-network reconfiguration and connectivity.
5. Modelled equipment limits and operating constraints.

They are concise summaries linked to pandapower 2.14.11 documentation (the project's installed version is 2.14.10), OpenStax, and the REDS test-system repository—not reproduced standards. Coverage is intentionally limited: additional approved sources are still needed for power factor and voltage-drop guidance, detailed load-transfer and critical-load prioritization methods, utility-specific protection coordination, and field safety procedures. The current network has no configured critical-load priority; no priority is invented. No universal operating limit is inferred from the simulation.

The project also generates a separate `project_network` record from the current Pandapower model before each agent workflow. It includes configured buses and voltages, line parameters and ratings, transformer details, load demand, switch locations/states, external-grid data, rule-engine limits, and available scenarios. It is refreshed by content hash when configuration changes; values are read from the network and are not invented.

To add references, place `.pdf`, `.txt`, `.md`, `.csv`, or `.json` files in `data/documents` (or a subfolder named for one of the knowledge categories). The agent workflow indexes these automatically before analysis; there is no dashboard upload or manual indexing step. Markdown files can begin with this metadata block:

```text
---
title: "Document title"
source_url: "https://..."
author: "Author, if stated"
organization: "Publisher or organization, if stated"
publication_date: "YYYY-MM-DD, if stated"
category: "protection_fault_analysis"
---
```

Missing metadata is left unset rather than guessed. PDF title/author/date are read from PDF metadata when present, and extracted chunks retain page numbers. Scanned/image-only PDFs require OCR and are not indexed. Re-running analysis updates changed documents, avoids re-embedding unchanged files, removes deleted files from the managed folders, and does not rebuild unrelated documents. You can also use `KnowledgeStore.remove_document(source)` from Python to remove one indexed document.

The database and generated vectors live in ignored local file `data/rag.sqlite3`. Default embeddings use deterministic local feature hashing (2048 dimensions, word and adjacent-token features); this is lexical retrieval, not a trained semantic embedding model. Configure `RAG_TOP_K` and `RAG_SIMILARITY_THRESHOLD` (default `0.08`) to tune retrieval. Basic tests use local/fake embeddings and mocked LLM responses and do not require a paid API key.

## Start the application

```powershell
.\.venv\Scripts\python.exe -m streamlit run .\dashboard\app.py
```

Open the URL printed by Streamlit (normally `http://localhost:8501`). Use the sidebar to run an operating scenario or inject a simulated fault. The dashboard contains network overview, measurements, alerts, agent analysis, and restoration/approval panels.

## Command-line examples

```powershell
.\.venv\Scripts\python.exe -m simulation.run --scenario normal_day
.\.venv\Scripts\python.exe -m simulation.run --scenario line_outage --element L8
.\.venv\Scripts\python.exe -m simulation.run --scenario transformer_overload
.\.venv\Scripts\python.exe -m simulation.run --scenario abnormal_voltage
.\.venv\Scripts\python.exe -m simulation.run --scenario time_based_load --hour 19
.\.venv\Scripts\python.exe -m simulation.run --fault feeder_breaker_trip --element SW_L8_A
.\.venv\Scripts\python.exe -m simulation.run --short-circuit-bus BUS18 --short-circuit-case max
```

Supported operating scenarios are `normal_day`, `peak_evening`, `sudden_spike`, `time_based_load`, `line_outage`, `transformer_overload`, and `abnormal_voltage`. Fault injection supports `line_outage`, `transformer_overload`, and `feeder_breaker_trip`. Short-circuit calculations are separate IEC 60909 studies and do not actuate any network.

## Workflow

1. Build the baseline feeder and calculate power flow.
2. Run an operating scenario or inject a simulated fault.
3. Generate electrical measurements and rule-based alerts.
4. Keep injected fault identity in a separate ground-truth field.
5. If configured, pass only alerts, measurements, and topology to the four agents.
6. Validate proposed switch operations on a temporary network copy.
7. Require explicit human approval before simulating restoration.
8. Save results under `data/results/`.

The LLM agents can recommend structured actions but cannot mutate the Pandapower network. The safety-review agent is advisory; the deterministic validator is authoritative for modeled constraints.
The evaluation helper treats each switch operation as one discrete restoration step; it does not claim to model real elapsed time.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
