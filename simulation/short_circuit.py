"""Short-circuit study calculations using pandapower's IEC 60909 implementation."""

from copy import deepcopy

import pandapower.shortcircuit as sc
import pandapower as pp

from simulation.results import save_json


def run_short_circuit_study(net, bus_id: str, *, case: str = "max") -> dict:
    """Calculate three-phase initial short-circuit current at a named bus."""
    if case not in ("max", "min"):
        raise ValueError("Short-circuit case must be 'max' or 'min'")
    matches = net.bus.index[net.bus.name == bus_id]
    if len(matches) != 1:
        raise ValueError(f"Unknown or ambiguous bus: {bus_id}")
    candidate = deepcopy(net)
    bus_idx = int(matches[0])
    try:
        sc.calc_sc(candidate, bus=bus_idx, case=case, fault="3ph")
    except (pp.LoadflowNotConverged, ValueError, TypeError) as exc:
        raise RuntimeError(f"Short-circuit calculation failed at {bus_id}: {exc}") from exc
    current = candidate.res_bus_sc.at[bus_idx, "ikss_ka"]
    if current != current:
        raise RuntimeError(f"Short-circuit current is unavailable at {bus_id}")
    result = {
        "study_type": "three_phase_short_circuit",
        "bus": bus_id,
        "case": case,
        "ikss_ka": round(float(current), 6),
        "simulation_only": True,
    }
    save_json(result)
    return result
