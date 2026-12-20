# GridSentinel AI simulation service

An independent backend simulation package. The grid in `grid_stub/build_grid.py` is a temporary example and can be replaced as long as it returns a pandapower network with named components.

## Install on Windows

Use Python 3.11 and run these commands from this directory in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

The API and simulations work without MySQL. Copying `.env.example` is optional. The database is enabled only when non-empty `DB_HOST`, `DB_USER`, and `DB_NAME` values are present. `DB_PASSWORD` may be empty (the common Laragon root setup), and `DB_PORT` defaults to `3306`.

To enable MySQL persistence on Windows with Laragon, start MySQL and create the database and table by running `sql/create_tables.sql` in HeidiSQL or the MySQL client. Uncomment and set the `DB_*` values in `.env`; do not commit `.env`. Startup attempts a connection with a short timeout. If the database is stopped or unreachable, the service still starts and simulation results continue to be written to `data/results/` as JSON. When MySQL is reachable, runs are also saved to `scenario_runs`.

## Run a simulation

```powershell
python -m simulation.run --scenario normal_day
python -m simulation.run --scenario line_outage --element L3
python -m simulation.run --scenario sudden_spike --element LD4
python -m simulation.run --fault feeder_breaker_trip --element SW_L3_A
```

Supported scenarios: `normal_day`, `peak_evening` (loads ×1.3), `sudden_spike` (one load ×1.8), `line_outage` (requires a named `--element`), and `transformer_overload` (loads behind transformer ×4). Fault types are `line_outage`, `transformer_overload`, and `feeder_breaker_trip`.

## Run the API

```powershell
uvicorn api.main:app --reload
```

Endpoints: `GET /health`, `GET /topology`, `GET /scenarios`, `POST /simulate`, `POST /inject-fault`, `GET /runs`, and `GET /runs/{id}`. Example request bodies:

Only `GET /runs` and `GET /runs/{id}` require an available MySQL database. They return HTTP 503 with `{"detail":"Database not available"}` when it is not available. `/health` reports separate `database_configured` and `database_connected` flags. All other endpoints, including both simulation POST routes, work without MySQL; JSON results are still saved locally.

```json
{"scenario":"line_outage","params":{"element":"L3"}}
```

```json
{"fault_type":"feeder_breaker_trip","element_id":"SW_L3_A"}
```

### Exact `GET /topology` response shape

Each collection is an array. Component `id` values come from the component `name` column (the dataframe index is used only when a name is empty). Bus references and switch element references are resolved to names. Switch `element_type` contains pandapower's element code (`l` for line, `t` for transformer, `b` for bus).

```json
{
  "buses": [{"id": "SW1", "vn_kv": 11.0, "in_service": true}],
  "lines": [{"id": "L1", "from_bus": "SW1", "to_bus": "F1", "length_km": 0.5, "in_service": true}],
  "trafos": [{"id": "TR1", "hv_bus": "SW1", "lv_bus": "TX_LV", "sn_mva": 0.5, "in_service": true}],
  "loads": [{"id": "LD1", "bus": "F1", "p_mw": 0.12, "q_mvar": 0.04, "in_service": true}],
  "switches": [{"id": "SW_L1_A", "bus": "SW1", "element": "L1", "element_type": "l", "closed": true}]
}
```

## Stable result JSON

Each CLI or API run writes a JSON file in `data/results/` and, when `.env` provides valid MySQL settings, a row in `scenario_runs`. Result keys are stable:

```json
{
  "run_id": 1,
  "timestamp": "2026-12-18T12:00:00+00:00",
  "scenario": "line_outage",
  "converged": true,
  "bus_vm_pu": {"SW1": 1.0},
  "line_loading_percent": {"L1": 12.3},
  "trafo_loading_percent": {"TR1": 36.4},
  "violations": [{"type": "loading", "element": "L1", "value": 101.2, "limit": 100}],
  "unsupplied_buses": [],
  "unsupplied_loads": []
}
```

The maps contain named elements as keys. If power flow does not converge, `converged` is false and result maps are empty; topology-based unsupplied lists are still reported. Voltage violations use 0.95–1.05 pu limits. Line and transformer loading violations use a 100 percent limit.

## Tests

```powershell
pytest
```
