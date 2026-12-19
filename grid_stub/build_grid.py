"""Build a compact 11 kV distribution network for simulation development."""

import pandapower as pp


def build_grid() -> pp.pandapowerNet:
    """Return a small radial four-feeder grid with two open tie lines."""
    net = pp.create_empty_network(name="GridSentinel four-feeder stub")
    buses = {"SW1": pp.create_bus(net, 11, name="SW1")}
    for feeder in range(1, 5):
        buses[f"F{feeder}"] = pp.create_bus(net, 11, name=f"F{feeder}")
        buses[f"E{feeder}"] = pp.create_bus(net, 11, name=f"E{feeder}")
    buses["TX_LV"] = pp.create_bus(net, 0.4, name="TX_LV")
    pp.create_ext_grid(net, buses["SW1"], vm_pu=1.0, name="Grid source")

    # A compact transformer branch gives the overload scenario a real target.
    pp.create_transformer_from_parameters(
        net, buses["SW1"], buses["TX_LV"], sn_mva=0.5, vn_hv_kv=11,
        vn_lv_kv=0.4, vk_percent=6, vkr_percent=1.2, pfe_kw=1,
        i0_percent=0.2, name="TR1",
    )
    pp.create_load(net, buses["TX_LV"], p_mw=0.10, q_mvar=0.03, name="LD9")
    pp.create_load(net, buses["TX_LV"], p_mw=0.08, q_mvar=0.02, name="LD10")

    line_idx = {}
    for feeder in range(1, 5):
        name = f"F{feeder}"
        for suffix, start, end in (("A", "SW1", name), ("B", name, f"E{feeder}")):
            line_name = f"L{len(line_idx) + 1}"
            idx = pp.create_line_from_parameters(
                net, buses[start], buses[end], length_km=0.5, r_ohm_per_km=0.3,
                x_ohm_per_km=0.3, c_nf_per_km=10, max_i_ka=0.4,
                name=line_name,
            )
            line_idx[line_name] = idx
            pp.create_switch(net, buses[start], idx, et="l", closed=True,
                             type="LBS", name=f"SW_{line_name}_A")
            pp.create_switch(net, buses[end], idx, et="l", closed=True,
                             type="LBS", name=f"SW_{line_name}_B")

    # Two normally open inter-feeder ties; each has switches at both ends.
    for tie_name, a, b in (("TIE1", "E1", "E2"), ("TIE2", "E3", "E4")):
        idx = pp.create_line_from_parameters(
            net, buses[a], buses[b], length_km=0.3, r_ohm_per_km=0.3,
            x_ohm_per_km=0.3, c_nf_per_km=10, max_i_ka=0.4,
            name=tie_name, in_service=False,
        )
        line_idx[tie_name] = idx
        pp.create_switch(net, buses[a], idx, et="l", closed=False,
                         type="LBS", name=f"SW_{tie_name}_A")
        pp.create_switch(net, buses[b], idx, et="l", closed=False,
                         type="LBS", name=f"SW_{tie_name}_B")

    for feeder in range(1, 5):
        pp.create_load(net, buses[f"F{feeder}"], p_mw=0.12, q_mvar=0.04,
                       name=f"LD{feeder}")
        pp.create_load(net, buses[f"E{feeder}"], p_mw=0.10, q_mvar=0.03,
                       name=f"LD{feeder + 4}")
    return net
