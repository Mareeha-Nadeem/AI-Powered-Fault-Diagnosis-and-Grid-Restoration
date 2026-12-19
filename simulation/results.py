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
    line_values = values("line", "res_line", "loading_percent") if converged else {}
    trafo_values = values("trafo", "res_trafo", "loading_percent") if converged else {}
    violations = []
    for name, value in bus_values.items():
        if value < 0.95 or value > 1.05:
            violations.append({"type": "voltage", "element": name, "value": value,
                               "limit": [0.95, 1.05]})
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
        "line_loading_percent": line_values,
        "trafo_loading_percent": trafo_values,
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
