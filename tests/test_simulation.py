"""Core simulation checks requested for GridSentinel."""

import pandapower as pp
import pytest
import asyncio
import json

from grid_stub.build_grid import build_grid
from simulation.runner import _unsupplied, inject_fault, run_scenario
from api.main import app


def _get_asgi(path):
    """Issue a minimal HTTP GET directly to ASGI, without a test-client extra."""
    messages = []
    request_sent = False

    async def receive():
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": b"", "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1", "method": "GET", "scheme": "http",
        "path": path, "raw_path": path.encode(), "query_string": b"",
        "headers": [], "client": ("testclient", 123), "server": ("testserver", 80),
    }
    asyncio.run(app(scope, receive, send))
    status = next(msg["status"] for msg in messages if msg["type"] == "http.response.start")
    body = b"".join(msg.get("body", b"") for msg in messages
                    if msg["type"] == "http.response.body")
    return status, json.loads(body)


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
