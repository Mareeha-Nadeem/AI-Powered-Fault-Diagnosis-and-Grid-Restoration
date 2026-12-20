---
title: "Electrical fundamentals and pandapower conventions"
source_url: "https://pandapower.readthedocs.io/en/v2.14.11/about/units.html"
organization: "pandapower documentation; OpenStax"
category: "electrical_fundamentals"
---
# Electrical fundamentals and pandapower conventions

These are concise source-attributed notes, not a substitute for the linked material.

## Quantities and power

- In pandapower, active power is represented in MW, reactive power in MVAr, and apparent-power ratings in MVA. Load elements expose active (`p_mw`) and reactive (`q_mvar`) demand.
- For a resistive element, Ohm's law relates voltage, current, and resistance (`V = I R`). Active electric power is related to voltage and current by `P = V I`.
- For a balanced three-phase system, pandapower uses line-to-line voltage, phase current, and aggregate three-phase power; the corresponding apparent-power magnitude is `S = sqrt(3) V_LL I`.
- For balanced load flow, pandapower expresses bus voltage in per-unit relative to the bus nominal voltage (`vn_kv`). The network apparent-power base is configured by `sn_mva`.
- Pandapower's unit documentation describes its sign conventions; load values use the consumer viewpoint, while generator-like elements use the generator viewpoint.
- pandapower documents balanced and unbalanced AC power flow and linearized DC power flow; calculated values depend on the modeled network and selected calculation.

## Source coverage limits

The cited pages establish the model's units and balanced three-phase conventions. They do not provide this knowledge base with sourced operating values for power factor, voltage-drop limits, or a full per-unit calculation procedure. Retrieve a separately approved reference before making claims that depend on those topics.

## Sources

- pandapower 2.14.11, "Unit System and Conventions": https://pandapower.readthedocs.io/en/v2.14.11/about/units.html
- pandapower 2.14.11, "Load": https://pandapower.readthedocs.io/en/v2.14.11/elements/load.html
- pandapower 2.14.11, "Run a Power Flow": https://pandapower.readthedocs.io/en/v2.14.11/powerflow/run.html
- OpenStax, *College Physics 2e*, section 20.4 "Electric Power and Energy": https://openstax.org/books/college-physics-2e/pages/20-4-electric-power-and-energy
