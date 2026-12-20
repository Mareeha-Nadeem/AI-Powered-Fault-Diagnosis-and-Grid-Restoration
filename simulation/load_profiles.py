"""Reproducible hourly load factors for the illustrative feeder."""

import pandapower as pp

DAILY_LOAD_FACTORS = (
    0.62, 0.58, 0.55, 0.53, 0.52, 0.55, 0.63, 0.76,
    0.85, 0.88, 0.86, 0.84, 0.82, 0.81, 0.82, 0.86,
    0.94, 1.08, 1.22, 1.30, 1.25, 1.10, 0.88, 0.72,
)


def apply_hourly_profile(net: pp.pandapowerNet, hour: int) -> float:
    """Scale active and reactive load demand using a 24-hour illustrative profile."""
    if not isinstance(hour, int) or not 0 <= hour < len(DAILY_LOAD_FACTORS):
        raise ValueError("hour must be an integer from 0 through 23")
    factor = DAILY_LOAD_FACTORS[hour]
    net.load.loc[net.load.in_service, "scaling"] *= factor
    return factor
