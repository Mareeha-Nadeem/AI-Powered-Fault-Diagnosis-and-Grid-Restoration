---
title: "Distribution network elements and topology"
source_url: "https://pandapower.readthedocs.io/en/v2.14.11/topology/create_graph.html"
organization: "pandapower documentation"
category: "distribution_networks"
---
# Distribution network elements and topology

These notes summarize the linked pandapower model documentation; they do not supply parameters for a particular network.

- A pandapower topology graph represents in-service buses as nodes and physical connections, such as lines and transformers, as edges. It can respect switch states when constructing connectivity.
- Line models connect a `from_bus` and `to_bus`. Their configured data can include length, resistance and reactance per kilometre, capacitance, parallel circuits, service state, current rating, and maximum loading.
- Two-winding transformers connect high- and low-voltage buses and include a nominal apparent-power rating and electrical parameters.
- Loads are attached to buses and represented with active and reactive power values; scaling and in-service state are part of the network configuration.
- Switches connect buses to lines, transformers, or other buses. Open/closed state changes whether the corresponding connection is present in the power-flow/topology model.
- Network reconfiguration analysis must use the actual connectivity and switch state. A graph is a connectivity representation, not an electrical power-flow result.

## Sources

- pandapower 2.14.11, "Create networkx graph": https://pandapower.readthedocs.io/en/v2.14.11/topology/create_graph.html
- pandapower 2.14.11, "Line": https://pandapower.readthedocs.io/en/v2.14.11/elements/line.html
- pandapower 2.14.11, "Transformer": https://pandapower.readthedocs.io/en/v2.14.11/elements/trafo.html
- pandapower 2.14.11, "Load": https://pandapower.readthedocs.io/en/v2.14.11/elements/load.html
- pandapower 2.14.11, "Switch": https://pandapower.readthedocs.io/en/v2.14.11/elements/switch.html
