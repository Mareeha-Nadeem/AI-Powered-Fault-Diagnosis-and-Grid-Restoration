---
title: "Modelled equipment limits and operating constraints"
source_url: "https://pandapower.readthedocs.io/en/v2.14.11/elements/line.html"
organization: "pandapower documentation"
category: "safety_operating_constraints"
---
# Modelled equipment limits and operating constraints

These notes identify model fields that can constrain a simulation. They are not field switching instructions, safety procedures, or authorization to operate equipment.

- A line model can carry a maximum current rating (`max_i_ka`) and maximum loading percentage. These values must come from the network configuration or an approved source; they must not be guessed.
- Transformer models include nominal apparent-power ratings and can include a maximum loading percentage.
- Switch metadata includes the switch type, state, and an optional normal-carry current rating (`in_ka`). The model's open/closed state changes connectivity.
- pandapower switch types include load switch, circuit breaker, load-break switch, and disconnecting switch labels. A type label alone does not model field interlocks or certify a switching sequence.
- The project applies configured voltage and loading limits through its rule engine and restoration validator. Those configured values are simulation constraints, not universal utility limits.
- Protection coordination and equipment ratings must be checked using appropriate project-specific sources. The public pandapower documentation describes model fields; it does not certify a real installation as safe.
- This project's deterministic restoration validator requires power-flow convergence, no unsupplied loads, radial topology, and compliance with its configured voltage and loading limits. It accepts line-switch operations and allows re-energizing unavailable lines only when they are modeled as tie lines.

## Sources

- pandapower 2.14.11, "Line": https://pandapower.readthedocs.io/en/v2.14.11/elements/line.html
- pandapower 2.14.11, "Transformer": https://pandapower.readthedocs.io/en/v2.14.11/elements/trafo.html
- pandapower 2.14.11, "Switch": https://pandapower.readthedocs.io/en/v2.14.11/elements/switch.html
- pandapower 2.14.11, "Protection": https://pandapower.readthedocs.io/en/v2.14.11/protection.html
