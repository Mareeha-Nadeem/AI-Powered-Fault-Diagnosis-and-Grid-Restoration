"""Core distribution-grid simulation checks."""

import pandapower as pp
import pytest

from grid_stub.build_grid import build_grid
from simulation.runner import _unsupplied, inject_fault, run_scenario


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
    result = run_scenario(build_grid(), scenario, **params)
    assert "converged" in result
    assert isinstance(result["violations"], list)


def test_fault_changes_results(monkeypatch):
    import simulation.runner as runner
    monkeypatch.setattr(runner, "save_json", lambda result: None)
    net = build_grid()
    normal = run_scenario(net, "normal_day")
    outage = inject_fault(net, "line_outage", "L3")
    assert normal["line_loading_percent"] != outage["line_loading_percent"] or \
           normal["unsupplied_buses"] != outage["unsupplied_buses"]


def test_nonconvergence_is_returned(monkeypatch):
    import simulation.runner as runner
    monkeypatch.setattr(runner, "save_json", lambda result: None)
    def fail(*args, **kwargs):
        raise pp.LoadflowNotConverged("forced test failure")
    monkeypatch.setattr(runner.pp, "runpp", fail)
    result = run_scenario(build_grid(), "normal_day")
    assert result["converged"] is False
    assert result["bus_vm_pu"] == {}


def test_unsupplied_lists_contain_names(monkeypatch):
    import simulation.runner as runner
    monkeypatch.setattr(runner, "save_json", lambda result: None)
    buses, loads = _unsupplied(build_grid())
    assert buses == []
    assert loads == []
    result = inject_fault(build_grid(), "line_outage", "L3")
    assert result["unsupplied_buses"]
    assert result["unsupplied_loads"]
    assert set(result["unsupplied_buses"]) <= set(build_grid().bus.name)
    assert set(result["unsupplied_loads"]) <= set(build_grid().load.name)
