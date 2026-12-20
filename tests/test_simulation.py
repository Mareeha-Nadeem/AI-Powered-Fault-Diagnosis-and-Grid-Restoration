"""Core simulation checks requested for GridSentinel."""

import pandapower as pp
import pytest
import asyncio
import json
import socket

from grid_stub.build_grid import build_grid
from simulation.runner import _unsupplied, inject_fault, run_scenario
from simulation import results as result_store
from api.main import app


async def _call_asgi(method, path, payload=None):
    """Issue a minimal HTTP request directly to ASGI, without test-client extras."""
    messages = []
    request_sent = False
    body = json.dumps(payload).encode() if payload is not None else b""

    async def receive():
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1", "method": method, "scheme": "http",
        "path": path, "raw_path": path.encode(), "query_string": b"",
        "headers": [(b"content-type", b"application/json")] if payload is not None else [],
        "client": ("testclient", 123), "server": ("testserver", 80),
    }
    await app(scope, receive, send)
    status = next(msg["status"] for msg in messages if msg["type"] == "http.response.start")
    body = b"".join(msg.get("body", b"") for msg in messages
                    if msg["type"] == "http.response.body")
    return status, json.loads(body)


def _get_asgi(path):
    """Issue an HTTP GET to the app without requiring httpx/TestClient."""
    return asyncio.run(_call_asgi("GET", path))


def test_grid_converges():
    net = build_grid()
    pp.runpp(net, numba=False)
    assert net.converged


@pytest.mark.parametrize("scenario,params", [
    ("normal_day", {}), ("peak_evening", {}), ("sudden_spike", {}),
    ("line_outage", {"element": "L3"}), ("transformer_overload", {}),
])
def test_scenarios_run(scenario, params, monkeypatch):
    import simulation.runner as runner
    monkeypatch.setattr(runner, "save_json", lambda result: None)
    monkeypatch.setattr(runner, "_save_mysql", lambda result: None)
    result = run_scenario(build_grid(), scenario, **params)
    assert "converged" in result
    assert isinstance(result["violations"], list)


def test_fault_changes_results(monkeypatch):
    import simulation.runner as runner
    monkeypatch.setattr(runner, "save_json", lambda result: None)
    monkeypatch.setattr(runner, "_save_mysql", lambda result: None)
    net = build_grid()
    normal = run_scenario(net, "normal_day")
    outage = inject_fault(net, "line_outage", "L3")
    assert normal["line_loading_percent"] != outage["line_loading_percent"] or \
           normal["unsupplied_buses"] != outage["unsupplied_buses"]


def test_nonconvergence_is_returned(monkeypatch):
    import simulation.runner as runner
    monkeypatch.setattr(runner, "save_json", lambda result: None)
    monkeypatch.setattr(runner, "_save_mysql", lambda result: None)
    def fail(*args, **kwargs):
        raise pp.LoadflowNotConverged("forced test failure")
    monkeypatch.setattr(runner.pp, "runpp", fail)
    result = run_scenario(build_grid(), "normal_day")
    assert result["converged"] is False
    assert result["bus_vm_pu"] == {}


def test_topology_returns_named_component_ids():
    status, data = _get_asgi("/topology")
    assert status == 200
    assert {"buses", "lines", "trafos", "loads", "switches"} == set(data)
    assert data["buses"][0]["id"] == "SW1"
    assert data["lines"][0]["id"] == "L1"
    assert data["lines"][0]["from_bus"] == "SW1"
    assert data["trafos"][0]["id"] == "TR1"
    assert data["loads"][0]["id"] == "LD9"
    assert data["switches"][0]["id"] == "SW_L1_A"
    assert data["switches"][0]["element"] == "L1"
    assert all(isinstance(row["id"], str)
               for collection in data.values() for row in collection)


def test_unsupplied_lists_contain_names(monkeypatch):
    import simulation.runner as runner
    monkeypatch.setattr(runner, "save_json", lambda result: None)
    monkeypatch.setattr(runner, "_save_mysql", lambda result: None)
    buses, loads = _unsupplied(build_grid())
    assert buses == []
    assert loads == []
    result = inject_fault(build_grid(), "line_outage", "L3")
    assert result["unsupplied_buses"]
    assert result["unsupplied_loads"]
    assert set(result["unsupplied_buses"]) <= set(build_grid().bus.name)
    assert set(result["unsupplied_loads"]) <= set(build_grid().load.name)


@pytest.mark.parametrize("database_mode", ["unconfigured", "unreachable"])
def test_app_runs_without_available_database(monkeypatch, database_mode):
    db_vars = ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME")
    for key in db_vars:
        monkeypatch.delenv(key, raising=False)

    if database_mode == "unreachable":
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            unused_port = listener.getsockname()[1]
        monkeypatch.setenv("DB_HOST", "127.0.0.1")
        monkeypatch.setenv("DB_PORT", str(unused_port))
        monkeypatch.setenv("DB_USER", "root")
        monkeypatch.setenv("DB_PASSWORD", "")
        monkeypatch.setenv("DB_NAME", "gridsentinel")

    async def exercise_app():
        async with app.router.lifespan_context(app):
            health_status, health_data = await _call_asgi("GET", "/health")
            assert health_status == 200
            assert health_data == {
                "status": "ok",
                "database_configured": database_mode == "unreachable",
                "database_connected": False,
            }
            for path in ("/scenarios", "/topology"):
                status, _ = await _call_asgi("GET", path)
                assert status == 200

            results_dir = result_store.RESULT_DIR
            previous_files = set(results_dir.glob("*.json")) if results_dir.exists() else set()
            simulate_status, simulate_data = await _call_asgi(
                "POST", "/simulate", {"scenario": "normal_day", "params": {}}
            )
            assert simulate_status == 200
            assert simulate_data["run_id"] is None
            assert results_dir.exists()
            assert set(results_dir.glob("*.json")) - previous_files

            fault_status, fault_data = await _call_asgi(
                "POST", "/inject-fault",
                {"fault_type": "line_outage", "element_id": "L3"},
            )
            assert fault_status == 200
            assert fault_data["run_id"] is None

            for path in ("/runs", "/runs/1"):
                status, error = await _call_asgi("GET", path)
                assert status == 503
                assert error == {"detail": "Database not available"}

    asyncio.run(exercise_app())
