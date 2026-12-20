# AI-Powered Fault Diagnosis and Grid Restoration

AI-Powered Fault Diagnosis and Grid Restoration is a distribution-grid monitoring and restoration application. It combines pandapower electrical calculations, deterministic rule-based fault detection, optional Gemini agents for diagnosis and planning, and a Streamlit + Plotly dashboard.

## What is implemented

- An IEEE 33-bus distribution feeder based on pandapower's `case33bw`, with named buses, lines, loads, five normally-open tie lines, line switches, and an upstream source transformer.
- Load scenarios, line outages, transformer overload, abnormal source voltage, feeder-switch trips, and IEC 60909 three-phase short-circuit studies.
- Rule-based alerts for voltage, thermal loading, unsupplied loads, line outages, switch state, and power-flow failure. Fault type and location are kept in a separate ground-truth field and are not passed into the agent workflow.
- Four structured agents: diagnosis, impact analysis, restoration planning, and safety review. They share a local SQLite vector store and retrieve user-supplied engineering references.
- Independent Pandapower validation for convergence, voltage, line/transformer loading, unsupplied loads, and radial topology. A bounded planning retry is available.
- Explicit human approval before applying a validated plan to a temporary simulated network copy.
- JSON simulation/workflow records and evaluation helpers for classification metrics, fault localization, and load-restoration percentage.

## Windows setup

Use Python 3.11 from the repository root in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

The dashboard and deterministic detection work without an API key. To enable Gemini agents and embedding-based retrieval, get a key from [Google AI Studio](https://aistudio.google.com/docs/api-key) and configure the local `.env` file:

```dotenv
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_API_KEY=replace-with-your-new-gemini-api-key
LLM_MODEL=gemini-helium
LLM_EMBEDDING_MODEL=gemini-embedding-001
```

The Gemini endpoint uses the OpenAI-compatible `/chat/completions` and `/embeddings` routes. Keep the key only in `.env`; do not commit it. When you run AI analysis or index references, the selected measurement context and document excerpts are sent to Gemini.

### Add engineering references for RAG

Upload `.txt`, `.md`, `.csv`, or `.json` files in the dashboard, or put them in `data/documents` and choose **Index documents**. Embeddings and chunks are stored in the local `data/rag.sqlite3` SQLite vector store. No engineering documents are bundled; use references you are authorized to use. PDF and DOCX ingestion are not implemented.

## Start the application

```powershell
streamlit run dashboard/app.py
```

Open the URL printed by Streamlit (normally `http://localhost:8501`). Use the sidebar to run an operating scenario or inject a simulated fault. The dashboard contains network overview, measurements, alerts, agent analysis, and restoration/approval panels.

## Command-line examples

```powershell
python -m simulation.run --scenario normal_day
python -m simulation.run --scenario line_outage --element L8
python -m simulation.run --scenario transformer_overload
python -m simulation.run --scenario abnormal_voltage
python -m simulation.run --scenario time_based_load --hour 19
python -m simulation.run --fault feeder_breaker_trip --element SW_L8_A
python -m simulation.run --short-circuit-bus BUS18 --short-circuit-case max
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
python -m pytest -q
```
