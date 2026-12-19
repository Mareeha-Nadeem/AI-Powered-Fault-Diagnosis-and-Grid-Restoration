"""Scenario definitions and mutation helpers."""

from collections.abc import Callable

import pandapower as pp

ScenarioMutator = Callable[[pp.pandapowerNet, dict], None]


def _normal(net: pp.pandapowerNet, params: dict) -> None:
    return None


def _peak(net: pp.pandapowerNet, params: dict) -> None:
    net.load.loc[net.load.in_service, "scaling"] *= float(params.get("factor", 1.3))


def _spike(net: pp.pandapowerNet, params: dict) -> None:
    name = params.get("element")
    if name is None:
        idx = net.load.index[net.load.in_service][0]
    else:
        matches = net.load.index[net.load.name == name]
        if len(matches) == 0:
            raise ValueError(f"Unknown load: {name}")
        idx = matches[0]
    net.load.at[idx, "scaling"] *= float(params.get("factor", 1.8))


def _line_outage(net: pp.pandapowerNet, params: dict) -> None:
    name = params.get("element")
    if not name:
        raise ValueError("line_outage requires params['element'] (line name)")
    matches = net.line.index[net.line.name == name]
    if len(matches) == 0:
        raise ValueError(f"Unknown line: {name}")
    idx = matches[0]
    net.line.at[idx, "in_service"] = False
    net.switch.loc[(net.switch.et == "l") & (net.switch.element == idx), "closed"] = False


def _transformer_overload(net: pp.pandapowerNet, params: dict) -> None:
    factor = float(params.get("factor", 4.0))
    if net.load.empty:
        return
    trafo_lv = set(net.trafo.lv_bus) if not net.trafo.empty else set()
    load_idxs = net.load.index[net.load.bus.isin(trafo_lv)]
    if len(load_idxs) == 0:
        raise ValueError("No loads connected to a transformer low-voltage bus")
    net.load.loc[load_idxs, "scaling"] *= factor


SCENARIOS: dict[str, ScenarioMutator] = {
    "normal_day": _normal,
    "peak_evening": _peak,
    "sudden_spike": _spike,
    "line_outage": _line_outage,
    "transformer_overload": _transformer_overload,
}


def apply_scenario(net: pp.pandapowerNet, name: str, params: dict) -> None:
    """Apply a named scenario in place or raise ValueError for invalid input."""
    try:
        mutator = SCENARIOS[name]
    except KeyError as exc:
        raise ValueError(f"Unknown scenario: {name}") from exc
    mutator(net, params)
