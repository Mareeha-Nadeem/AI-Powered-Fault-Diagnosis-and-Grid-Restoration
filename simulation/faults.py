"""Fault injection helpers for supported grid elements."""

import pandapower as pp


def inject_fault(net: pp.pandapowerNet, fault_type: str, element_id: str) -> None:
    """Mutate a network to represent a fault; caller should run a power flow."""
    if fault_type == "line_outage":
        matches = net.line.index[net.line.name == element_id]
        if len(matches) == 0:
            raise ValueError(f"Unknown line: {element_id}")
        idx = matches[0]
        net.line.at[idx, "in_service"] = False
        net.switch.loc[(net.switch.et == "l") & (net.switch.element == idx), "closed"] = False
    elif fault_type == "transformer_overload":
        matches = net.trafo.index[net.trafo.name == element_id]
        if len(matches) == 0:
            raise ValueError(f"Unknown transformer: {element_id}")
        lv_bus = net.trafo.at[matches[0], "lv_bus"]
        loads = net.load.index[net.load.bus == lv_bus]
        if len(loads) == 0:
            raise ValueError(f"No loads on transformer {element_id}")
        net.load.loc[loads, "scaling"] *= 4.0
    elif fault_type == "feeder_breaker_trip":
        matches = net.switch.index[net.switch.name == element_id]
        if len(matches) == 0:
            raise ValueError(f"Unknown breaker/switch: {element_id}")
        net.switch.at[matches[0], "closed"] = False
    else:
        raise ValueError(f"Unsupported fault type: {fault_type}")
