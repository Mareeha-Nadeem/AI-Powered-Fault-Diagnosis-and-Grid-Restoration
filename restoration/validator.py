"""Deterministic switch-plan validation against a temporary pandapower network."""

from copy import deepcopy

import networkx as nx
import pandapower as pp

from detection.rule_engine import DetectionLimits
from simulation.results import assemble_result
from simulation.runner import _unsupplied


def _switch_index(net: pp.pandapowerNet, component: str) -> int:
    matches = net.switch.index[net.switch.name == component]
    if len(matches) != 1:
        raise ValueError(f"Unknown or ambiguous switch: {component}")
    return int(matches[0])


def _line_index(net: pp.pandapowerNet, element_index: int) -> int:
    matches = net.line.index[net.line.index == element_index]
    if len(matches) != 1:
        raise ValueError(f"Switch references an unknown line index: {element_index}")
    return int(matches[0])


def apply_switch_plan(net: pp.pandapowerNet, operations: list[dict]) -> pp.pandapowerNet:
    """Apply a bounded list of named line-switch operations to a network copy."""
    if not isinstance(operations, list):
        raise ValueError("Switch plan must be a list")
    if len(operations) > 20:
        raise ValueError("Switch plan may contain at most 20 operations")
    candidate = deepcopy(net)
    touched = set()
    for action in operations:
        if not isinstance(action, dict):
            raise ValueError("Each switching operation must be an object")
        operation = action.get("operation")
        component = action.get("component")
        if operation not in ("open", "close") or not isinstance(component, str):
            raise ValueError("Each operation needs open/close and a switch component ID")
        switch_idx = _switch_index(candidate, component)
        if switch_idx in touched:
            raise ValueError(f"Switch appears more than once in plan: {component}")
        touched.add(switch_idx)
        switch = candidate.switch.loc[switch_idx]
        if str(switch.et).lower() != "l":
            raise ValueError(f"Only line switches are supported: {component}")
        line_idx = _line_index(candidate, int(switch.element))
        line_name = str(candidate.line.at[line_idx, "name"])
        if operation == "close" and not candidate.line.at[line_idx, "in_service"]:
            if not line_name.upper().startswith("TIE"):
                raise ValueError(f"Cannot re-energize an unavailable line: {line_name}")
        candidate.switch.at[switch_idx, "closed"] = operation == "close"

    for line_idx, line in candidate.line.iterrows():
        line_switches = candidate.switch[
            (candidate.switch.et == "l") & (candidate.switch.element == line_idx)
        ]
        if line_switches.empty:
            continue
        all_closed = bool(line_switches.closed.all())
        line_name = str(line.get("name", ""))
        if line_name.upper().startswith("TIE"):
            candidate.line.at[line_idx, "in_service"] = all_closed
        elif not all_closed:
            candidate.line.at[line_idx, "in_service"] = False
    return candidate


def loads_unreachable_with_available_switches(net: pp.pandapowerNet) -> list[str]:
    """Find loads no switching plan can connect to a source using available lines."""
    candidate = deepcopy(net)
    for line_idx, line in candidate.line.iterrows():
        line_name = str(line.get("name", "")).upper()
        line_switches = candidate.switch[
            (candidate.switch.et == "l") & (candidate.switch.element == line_idx)
        ]
        if line_name.startswith("TIE"):
            candidate.line.at[line_idx, "in_service"] = True
        elif not candidate.line.at[line_idx, "in_service"]:
            continue
        if not line_switches.empty:
            candidate.switch.loc[line_switches.index, "closed"] = True
    _, unsupplied_loads = _unsupplied(candidate)
    return sorted(unsupplied_loads)


def _radial(candidate: pp.pandapowerNet) -> bool:
    graph = nx.Graph()
    graph.add_nodes_from(
        int(idx) for idx, row in candidate.bus.iterrows() if row.in_service
    )
    for idx, line in candidate.line[candidate.line.in_service].iterrows():
        line_switches = candidate.switch[
            (candidate.switch.et == "l") & (candidate.switch.element == idx)
        ]
        if line_switches.empty or line_switches.closed.all():
            graph.add_edge(int(line.from_bus), int(line.to_bus))
    for _, transformer in candidate.trafo[candidate.trafo.in_service].iterrows():
        graph.add_edge(int(transformer.hv_bus), int(transformer.lv_bus))
    return all(
        not nx.cycle_basis(graph.subgraph(component))
        for component in nx.connected_components(graph)
    )


def validate_switch_plan(net: pp.pandapowerNet, operations: list[dict],
                         limits: DetectionLimits = DetectionLimits()) -> tuple[dict, pp.pandapowerNet]:
    """Return a detailed report and the tested copy; never mutate the input network."""
    candidate = apply_switch_plan(net, operations)
    unsupplied_bus_names, unsupplied_load_names = _unsupplied(candidate)
    converged = False
    error = None
    try:
        pp.runpp(candidate, numba=False)
        converged = bool(candidate.converged)
    except Exception as exc:
        error = str(exc)
    measurements = assemble_result(
        candidate, "restoration_validation", converged,
        unsupplied_bus_names, unsupplied_load_names,
    )
    violations = []
    for bus_id, voltage in measurements["bus_vm_pu"].items():
        if voltage < limits.voltage_min_pu or voltage > limits.voltage_max_pu:
            violations.append({
                "type": "voltage", "element": bus_id, "value": voltage,
                "limit": [limits.voltage_min_pu, limits.voltage_max_pu],
            })
    for line_id, loading in measurements["line_loading_percent"].items():
        if loading > limits.line_loading_percent:
            violations.append({
                "type": "line_loading", "element": line_id, "value": loading,
                "limit": limits.line_loading_percent,
            })
    for transformer_id, loading in measurements["trafo_loading_percent"].items():
        if loading > limits.transformer_loading_percent:
            violations.append({
                "type": "transformer_loading", "element": transformer_id, "value": loading,
                "limit": limits.transformer_loading_percent,
            })
    radial = _radial(candidate)
    if not radial:
        violations.append({"type": "radial_topology", "element": "network"})
    report = {
        "converged": converged,
        "valid": bool(converged and not violations and not unsupplied_load_names),
        "violations": violations,
        "unsupplied_buses": sorted(unsupplied_bus_names),
        "unsupplied_loads": sorted(unsupplied_load_names),
        "radial_topology": radial,
        "measurements": measurements,
        "error": error,
    }
    return report, candidate


def apply_approved_restoration(net: pp.pandapowerNet, operations: list[dict],
                               validation: dict, approved: bool) -> tuple[dict, pp.pandapowerNet]:
    """Apply a plan only after explicit human approval and successful validation."""
    if approved is not True:
        raise ValueError("Human approval is required before simulated restoration")
    if not validation.get("valid", False):
        raise ValueError("Only a successfully validated plan can be approved")
    restored = apply_switch_plan(net, operations)
    try:
        pp.runpp(restored, numba=False)
    except Exception as exc:
        raise RuntimeError(f"Approved simulation restoration failed to converge: {exc}") from exc
    if not restored.converged:
        raise RuntimeError("Approved simulation restoration did not converge")
    unsupplied_bus_names, unsupplied_load_names = _unsupplied(restored)
    result = assemble_result(
        restored, "approved_simulated_restoration", True,
        unsupplied_bus_names, unsupplied_load_names,
    )
    return result, restored
