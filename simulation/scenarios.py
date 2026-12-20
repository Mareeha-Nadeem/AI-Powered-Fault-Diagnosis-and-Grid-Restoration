"""Scenario definitions and mutation helpers."""

from collections.abc import Callable
import math

import pandapower as pp

from .load_profiles import apply_hourly_profile

ScenarioMutator = Callable[[pp.pandapowerNet, dict], None]


def _positive_factor(params: dict, default: float) -> float:
    try:
        factor = float(params.get("factor", default))
    except (TypeError, ValueError) as exc:
        raise ValueError("factor must be a positive finite number") from exc
    if not math.isfinite(factor) or factor <= 0:
        raise ValueError("factor must be a positive finite number")
    return factor


def _normal(net: pp.pandapowerNet, params: dict) -> None:
    return None


def _peak(net: pp.pandapowerNet, params: dict) -> None:
    net.load.loc[net.load.in_service, "scaling"] *= _positive_factor(params, 1.3)


def _spike(net: pp.pandapowerNet, params: dict) -> None:
    name = params.get("element")
    if name is None:
        idx = net.load.index[net.load.in_service][0]
    else:
        matches = net.load.index[net.load.name == name]
        if len(matches) == 0:
            raise ValueError(f"Unknown load: {name}")
        idx = matches[0]
    net.load.at[idx, "scaling"] *= _positive_factor(params, 1.8)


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
    factor = _positive_factor(params, 3.0)
    if net.load.empty:
        return
    transformer_name = params.get("element")
    transformers = net.trafo
    if transformer_name:
        transformers = transformers[transformers.name == transformer_name]
        if transformers.empty:
            raise ValueError(f"Unknown transformer: {transformer_name}")
    if transformers.empty:
        raise ValueError("No transformer is available for the overload scenario")
    transformer_buses = set(transformers.lv_bus)
    bus_graph = {int(bus): set() for bus in net.bus.index}
    for idx, line in net.line[net.line.in_service].iterrows():
        line_switches = net.switch[(net.switch.et == "l") &
                                   (net.switch.element == idx)]
        if not line_switches.empty and not line_switches.closed.all():
            continue
        start, end = int(line.from_bus), int(line.to_bus)
        bus_graph[start].add(end)
        bus_graph[end].add(start)
    reachable = set(transformer_buses)
    frontier = list(transformer_buses)
    while frontier:
        bus = frontier.pop()
        for neighbour in bus_graph[bus] - reachable:
            reachable.add(neighbour)
            frontier.append(neighbour)
    load_idxs = net.load.index[net.load.bus.isin(reachable) & net.load.in_service]
    if len(load_idxs) == 0:
        raise ValueError("No active loads are supplied by the transformer")
    net.load.loc[load_idxs, "scaling"] *= factor


def _abnormal_voltage(net: pp.pandapowerNet, params: dict) -> None:
    try:
        voltage_pu = float(params.get("voltage_pu", 0.9))
    except (TypeError, ValueError) as exc:
        raise ValueError("voltage_pu must be between 0.5 and 1.1") from exc
    if not math.isfinite(voltage_pu) or not 0.5 <= voltage_pu <= 1.1:
        raise ValueError("voltage_pu must be between 0.5 and 1.1")
    if net.ext_grid.empty:
        raise ValueError("No external grid is available to set source voltage")
    net.ext_grid.loc[net.ext_grid.index[0], "vm_pu"] = voltage_pu


def _time_based_load(net: pp.pandapowerNet, params: dict) -> None:
    apply_hourly_profile(net, params.get("hour", 12))


SCENARIOS: dict[str, ScenarioMutator] = {
    "normal_day": _normal,
    "peak_evening": _peak,
    "sudden_spike": _spike,
    "line_outage": _line_outage,
    "transformer_overload": _transformer_overload,
    "abnormal_voltage": _abnormal_voltage,
    "time_based_load": _time_based_load,
}


def apply_scenario(net: pp.pandapowerNet, name: str, params: dict) -> None:
    """Apply a named scenario in place or raise ValueError for invalid input."""
    try:
        mutator = SCENARIOS[name]
    except KeyError as exc:
        raise ValueError(f"Unknown scenario: {name}") from exc
    mutator(net, params)
