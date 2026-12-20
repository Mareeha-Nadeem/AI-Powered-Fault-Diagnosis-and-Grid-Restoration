---
title: "Distribution network reconfiguration and connectivity"
source_url: "https://www.dejazzer.com/reds.html"
author: "Rajesh Kavasseri; Cristinel Ababei"
organization: "REDS: Repository of Distribution Systems"
category: "distribution_restoration"
---
# Distribution network reconfiguration and connectivity

The REDS page describes a public collection of radial and meshed distribution-system test cases used in research on topics including network reconfiguration, load balancing, and contingency analysis. It is a catalogue of test systems and cited research, not a switching procedure or restoration operating manual.

Pandapower's topology functions can represent buses and branches as a graph, account for open switches, find connected buses, and identify buses that are not electrically connected to an external grid. These are connectivity checks; restoration feasibility still depends on electrical calculations, equipment ratings, protection, and the project's deterministic validator.

The project-specific network document supplies this simulation's actual tie-switch locations, switch states, loads, topology, and configured limits. Do not infer missing switch ratings or operational permissions from the REDS test-case catalogue.

## Sources

- REDS, "REpository of Distribution Systems": https://www.dejazzer.com/reds.html
- pandapower 2.14.11, "Topological Searches": https://pandapower.readthedocs.io/en/v2.14.11/topology/searches.html
- pandapower 2.14.11, "Create networkx graph": https://pandapower.readthedocs.io/en/v2.14.11/topology/create_graph.html
