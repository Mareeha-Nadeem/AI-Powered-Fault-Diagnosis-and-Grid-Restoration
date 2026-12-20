---
title: "Protection systems and short-circuit analysis in pandapower"
source_url: "https://pandapower.readthedocs.io/en/v2.14.11/shortcircuit/currents.html"
organization: "pandapower documentation"
category: "protection_fault_analysis"
---
# Protection systems and short-circuit analysis

These are implementation notes about pandapower capabilities, not a protection-setting guide.

- The pandapower short-circuit module documents calculations aligned with IEC 60909 and supports symmetrical three-phase, asymmetrical two-phase, and single-phase line-to-ground faults. Two-phase faults with earthing are listed as unavailable in the cited documentation.
- Supported short-circuit current outputs include initial symmetrical current (`ikss`), peak current (`ip`), and equivalent thermal current (`ith`), subject to the documented model limitations.
- The pandapower protection module models overcurrent relays and fuses. Its relay workflow includes parameterization, measurement, and trip-decision stages; the documentation also describes analysing coordination between protective devices.
- The project rule engine flags voltage outside its configured range and line or transformer loading above its configured thresholds. These are simulation alerts, not universal protection settings.
- A short-circuit calculation and a relay trip decision are model outputs. Neither is evidence that a real-world device has operated.
- The pandapower documentation references IEC 60909 for its method. This knowledge base does not include or reproduce the standard.

## Sources

- pandapower 2.14.11, "Short-Circuit Currents": https://pandapower.readthedocs.io/en/v2.14.11/shortcircuit/currents.html
- pandapower 2.14.11, "Protection": https://pandapower.readthedocs.io/en/v2.14.11/protection.html
