"""Serialize the current pandapower configuration as project-specific RAG content."""

import math
from dataclasses import asdict, is_dataclass
from collections.abc import Mapping


def _json_value(value):
    if value is None or isinstance(value, (bool, int, str)):
        return value
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(numeric):
        return None
    return numeric


def _name(network, table: str, index) -> str:
    value = getattr(network, table).at[index, "name"]
    if value is None or str(value).strip().lower() in {"", "nan"}:
        return str(index)
    return str(value)


def _field(row, name: str):
    return _json_value(row[name]) if name in row.index else None


def project_network_snapshot(network, limits=None, scenarios=None) -> dict:
    """Return only values present in the supplied network and application config."""
    buses = [
        {
            "id": _name(network, "bus", index),
            "vn_kv": _field(row, "vn_kv"),
            "in_service": bool(row.in_service),
        }
        for index, row in network.bus.iterrows()
    ]
    lines = []
    for index, row in network.line.iterrows():
        lines.append(
            {
                "id": _name(network, "line", index),
                "from_bus": _name(network, "bus", row.from_bus),
                "to_bus": _name(network, "bus", row.to_bus),
                "length_km": _field(row, "length_km"),
                "r_ohm_per_km": _field(row, "r_ohm_per_km"),
                "x_ohm_per_km": _field(row, "x_ohm_per_km"),
                "c_nf_per_km": _field(row, "c_nf_per_km"),
                "max_i_ka": _field(row, "max_i_ka"),
                "max_loading_percent": _field(row, "max_loading_percent"),
                "parallel": _field(row, "parallel"),
                "df": _field(row, "df"),
                "in_service": bool(row.in_service),
            }
        )
    transformers = [
        {
            "id": _name(network, "trafo", index),
            "hv_bus": _name(network, "bus", row.hv_bus),
            "lv_bus": _name(network, "bus", row.lv_bus),
            "sn_mva": _field(row, "sn_mva"),
            "vn_hv_kv": _field(row, "vn_hv_kv"),
            "vn_lv_kv": _field(row, "vn_lv_kv"),
            "vk_percent": _field(row, "vk_percent"),
            "vkr_percent": _field(row, "vkr_percent"),
            "pfe_kw": _field(row, "pfe_kw"),
            "i0_percent": _field(row, "i0_percent"),
            "max_loading_percent": _field(row, "max_loading_percent"),
            "in_service": bool(row.in_service),
        }
        for index, row in network.trafo.iterrows()
    ]
    loads = [
        {
            "id": _name(network, "load", index),
            "bus": _name(network, "bus", row.bus),
            "p_mw": _field(row, "p_mw"),
            "q_mvar": _field(row, "q_mvar"),
            "scaling": _field(row, "scaling"),
            "priority": _field(row, "priority"),
            "in_service": bool(row.in_service),
        }
        for index, row in network.load.iterrows()
    ]
    switches = []
    element_tables = {"l": "line", "t": "trafo", "b": "bus"}
    for index, row in network.switch.iterrows():
        element_type = str(row.et).lower()
        table = element_tables.get(element_type)
        switches.append(
            {
                "id": _name(network, "switch", index),
                "bus": _name(network, "bus", row.bus),
                "element_type": element_type,
                "element": _name(network, table, row.element) if table else str(row.element),
                "type": _field(row, "type"),
                "closed": bool(row.closed),
                "in_ka": _field(row, "in_ka"),
            }
        )
    external_grids = [
        {
            "bus": _name(network, "bus", row.bus),
            "vm_pu": _field(row, "vm_pu"),
            "s_sc_max_mva": _field(row, "s_sc_max_mva"),
            "s_sc_min_mva": _field(row, "s_sc_min_mva"),
            "rx_max": _field(row, "rx_max"),
        }
        for _, row in network.ext_grid.iterrows()
    ]
    if limits is None:
        from detection.rule_engine import DetectionLimits

        limits = DetectionLimits()
    configured_limits = asdict(limits) if is_dataclass(limits) else dict(limits)
    restoration_constraints = {
        "power_flow_must_converge": True,
        "unsupplied_loads_allowed": False,
        "radial_topology_required": True,
        "maximum_switch_operations": 20,
        "supported_switch_element_type": "line",
        "unavailable_lines_may_only_be_reenergized_if_tie": True,
        "voltage_range_pu": [
            _json_value(configured_limits["voltage_min_pu"]),
            _json_value(configured_limits["voltage_max_pu"]),
        ],
        "line_loading_limit_percent": _json_value(
            configured_limits["line_loading_percent"]
        ),
        "transformer_loading_limit_percent": _json_value(
            configured_limits["transformer_loading_percent"]
        ),
    }
    available_scenarios = (
        sorted(scenarios.keys()) if isinstance(scenarios, Mapping) else sorted(scenarios or [])
    )
    return {
        "name": str(network.name),
        "base_mva": _json_value(network.sn_mva),
        "buses": buses,
        "lines": lines,
        "transformers": transformers,
        "loads": loads,
        "switches": switches,
        "external_grids": external_grids,
        "topology_summary": {
            "bus_count": len(buses),
            "line_count": len(lines),
            "normally_open_lines": [
                line["id"] for line in lines if not line["in_service"]
            ],
        },
        "configured_operating_limits": configured_limits,
        "restoration_validation_constraints": restoration_constraints,
        "available_simulation_scenarios": available_scenarios,
    }
