"""Stable JSON-shaped result assembly and local result persistence."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pandapower as pp

RESULT_DIR = Path(__file__).resolve().parents[1] / "data" / "results"


def assemble_result(net: pp.pandapowerNet, scenario: str, converged: bool,
                    unsupplied_buses: list[str], unsupplied_loads: list[str]) -> dict:
    """Build a JSON-serializable result with stable keys and named elements."""
    def values(table: str, result: str, column: str, round_to: int = 6) -> dict:
        source = getattr(net, table)
        output = getattr(net, result)
        mapped = {}
        for idx, row in source.iterrows():
            if idx in output.index and row.get("name"):
                value = output.at[idx, column]
                if value is not None and value == value:
                    mapped[str(row["name"])] = round(float(value), round_to)
        return mapped

    bus_values = values("bus", "res_bus", "vm_pu") if converged else {}
    bus_angles = values("bus", "res_bus", "va_degree") if converged else {}
    line_values = values("line", "res_line", "loading_percent") if converged else {}
    line_currents = values("line", "res_line", "i_from_ka") if converged else {}
    line_losses = values("line", "res_line", "pl_mw") if converged else {}
    trafo_values = values("trafo", "res_trafo", "loading_percent") if converged else {}
    trafo_p = values("trafo", "res_trafo", "p_hv_mw") if converged else {}
    trafo_q = values("trafo", "res_trafo", "q_hv_mvar") if converged else {}
    trafo_losses = values("trafo", "res_trafo", "pl_mw") if converged else {}
    load_p = {
        str(row["name"]): round(float(row.p_mw * row.scaling), 6)
        for _, row in net.load.iterrows() if row.in_service and row.get("name")
    }
    load_q = {
        str(row["name"]): round(float(row.q_mvar * row.scaling), 6)
        for _, row in net.load.iterrows() if row.in_service and row.get("name")
    }
    line_status = {}
    for idx, row in net.line.iterrows():
        if not row.get("name"):
            continue
        line_status[str(row["name"])] = bool(row.in_service)
    switch_status = {
        str(row["name"]): bool(row.closed)
        for _, row in net.switch.iterrows() if row.get("name")
    }
    violations = []
    for name, value in bus_values.items():
        if value < 0.89 or value > 1.05:
            violations.append({"type": "voltage", "element": name, "value": value,
                               "limit": [0.89, 1.05]})
    for name, value in line_values.items():
        if value > 100:
            violations.append({"type": "loading", "element": name, "value": value,
                               "limit": 100})
    for name, value in trafo_values.items():
        if value > 100:
            violations.append({"type": "loading", "element": name, "value": value,
                               "limit": 100})
    return {
        "run_id": None,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scenario": scenario,
        "converged": bool(converged),
        "bus_vm_pu": bus_values,
        "bus_va_degree": bus_angles,
        "line_loading_percent": line_values,
        "line_current_ka": line_currents,
        "line_losses_mw": line_losses,
        "trafo_loading_percent": trafo_values,
        "trafo_p_mw": trafo_p,
        "trafo_q_mvar": trafo_q,
        "trafo_losses_mw": trafo_losses,
        "load_p_mw": load_p,
        "load_q_mvar": load_q,
        "line_in_service": line_status,
        "switch_closed": switch_status,
        "voltage_limits_pu": [0.89, 1.05],
        "line_loading_limit_percent": 100.0,
        "trafo_loading_limit_percent": 100.0,
        "total_losses_mw": round(sum(line_losses.values()) + sum(trafo_losses.values()), 6),
        "violations": violations,
        "unsupplied_buses": sorted(unsupplied_buses),
        "unsupplied_loads": sorted(unsupplied_loads),
    }


def save_json(result: dict, directory: Path = RESULT_DIR) -> Path:
    """Write result JSON and return its path."""
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = directory / f"{stamp}.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    return path
