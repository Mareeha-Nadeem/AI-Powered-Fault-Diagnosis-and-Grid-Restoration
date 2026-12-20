"""Build an IEEE 33-bus distribution feeder with a simulated source transformer."""

import pandapower as pp
import pandapower.networks as pn


def build_grid() -> pp.pandapowerNet:
    """Return a named IEEE-33 feeder with controllable sectionalizing/tie switches."""
    net = pn.case33bw()

    for idx in net.bus.index:
        net.bus.at[idx, "name"] = f"BUS{idx + 1:02d}"
    for idx in net.load.index:
        net.load.at[idx, "name"] = f"LD{idx + 1}"

    source_bus = int(net.ext_grid.bus.iloc[0])
    net.ext_grid.at[net.ext_grid.index[0], "s_sc_max_mva"] = 500.0
    net.ext_grid.at[net.ext_grid.index[0], "rx_max"] = 0.1
    net.ext_grid.at[net.ext_grid.index[0], "s_sc_min_mva"] = 400.0
    high_voltage_bus = pp.create_bus(net, vn_kv=110.0, name="GRID_HV")
    net.ext_grid.at[net.ext_grid.index[0], "bus"] = high_voltage_bus
    pp.create_transformer_from_parameters(
        net,
        hv_bus=high_voltage_bus,
        lv_bus=source_bus,
        sn_mva=15.0,
        vn_hv_kv=110.0,
        vn_lv_kv=12.66,
        vk_percent=8.0,
        vkr_percent=0.5,
        pfe_kw=10.0,
        i0_percent=0.1,
        name="TR1",
    )

    for idx in net.line.index:
        is_tie = not bool(net.line.at[idx, "in_service"])
        net.line.at[idx, "max_i_ka"] = 0.4
        net.line.at[idx, "name"] = (
            f"TIE{idx - 31}" if is_tie else f"L{idx + 1}"
        )
        line_name = net.line.at[idx, "name"]
        for side, bus in (("A", int(net.line.at[idx, "from_bus"])),
                          ("B", int(net.line.at[idx, "to_bus"]))):
            pp.create_switch(
                net,
                bus=bus,
                element=int(idx),
                et="l",
                closed=not is_tie,
                type="LBS",
                name=f"SW_{line_name}_{side}",
            )

    net.name = "IEEE 33-bus distribution feeder (simulation)"
    return net
