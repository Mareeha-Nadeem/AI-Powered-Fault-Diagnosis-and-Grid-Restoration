"""Named, JSON-compatible views of a pandapower network topology."""

import pandapower as pp


def _name(net: pp.pandapowerNet, table: str, index: int) -> str:
    value = getattr(net, table).at[index, "name"]
    if value is None or str(value).strip() in ("", "nan"):
        return str(index)
    return str(value)


def network_topology(net: pp.pandapowerNet) -> dict:
    """Return component IDs and relationships without exposing dataframe indices."""
    buses = [
        {"id": _name(net, "bus", idx), "vn_kv": float(row.vn_kv),
         "in_service": bool(row.in_service)}
        for idx, row in net.bus.iterrows()
    ]
    lines = [
        {"id": _name(net, "line", idx), "from_bus": _name(net, "bus", row.from_bus),
         "to_bus": _name(net, "bus", row.to_bus), "in_service": bool(row.in_service),
         "max_i_ka": float(row.max_i_ka),
         "max_loading_percent": float(row.max_loading_percent)}
        for idx, row in net.line.iterrows()
    ]
    transformers = [
        {"id": _name(net, "trafo", idx), "hv_bus": _name(net, "bus", row.hv_bus),
         "lv_bus": _name(net, "bus", row.lv_bus), "sn_mva": float(row.sn_mva),
         "in_service": bool(row.in_service)}
        for idx, row in net.trafo.iterrows()
    ]
    loads = [
        {"id": _name(net, "load", idx), "bus": _name(net, "bus", row.bus),
         "p_mw": float(row.p_mw), "q_mvar": float(row.q_mvar),
         "in_service": bool(row.in_service)}
        for idx, row in net.load.iterrows()
    ]
    switches = []
    for idx, row in net.switch.iterrows():
        element_table = {"l": "line", "t": "trafo", "b": "bus"}.get(str(row.et).lower())
        element_id = (_name(net, element_table, row.element)
                      if element_table else str(row.element))
        switches.append({
            "id": _name(net, "switch", idx),
            "bus": _name(net, "bus", row.bus),
            "element": element_id,
            "element_type": str(row.et).lower(),
            "closed": bool(row.closed),
        })
    return {
        "name": str(net.name),
        "buses": buses,
        "lines": lines,
        "transformers": transformers,
        "loads": loads,
        "switches": switches,
    }
