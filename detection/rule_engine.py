"""Measurement-driven fault rules; this module never receives injected-fault labels."""

from dataclasses import dataclass
from datetime import datetime, timezone
import math
from uuid import uuid4


@dataclass(frozen=True)
class DetectionLimits:
    """Configurable operating thresholds for the simulation's rule engine."""

    voltage_min_pu: float = 0.89
    voltage_max_pu: float = 1.05
    line_loading_percent: float = 100.0
    transformer_loading_percent: float = 100.0
    short_circuit_current_ka: float | None = None

    def __post_init__(self):
        voltage_limits = (self.voltage_min_pu, self.voltage_max_pu)
        if not all(math.isfinite(value) for value in voltage_limits) or not (
            0 < self.voltage_min_pu < self.voltage_max_pu
        ):
            raise ValueError("Voltage limits must be positive and ordered")
        loading_limits = (self.line_loading_percent, self.transformer_loading_percent)
        if not all(math.isfinite(value) and value > 0 for value in loading_limits):
            raise ValueError("Loading limits must be positive")
        if self.short_circuit_current_ka is not None and (
            not math.isfinite(self.short_circuit_current_ka)
            or self.short_circuit_current_ka <= 0
        ):
            raise ValueError("Short-circuit current limit must be positive")


def detect_faults(measurements: dict, topology: dict,
                  limits: DetectionLimits = DetectionLimits()) -> list[dict]:
    """Generate structured alerts from measurements and expected topology only."""
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    alerts = []

    def add(event_type: str, component: str, value, severity: str, message: str) -> None:
        alerts.append({
            "alert_id": f"F-{uuid4().hex[:10].upper()}",
            "event_type": event_type,
            "affected_component": component,
            "observed_value": value,
            "severity": severity,
            "timestamp": timestamp,
            "message": message,
        })

    if measurements.get("converged") is False:
        add("power_flow_failure", "network", False, "high",
            "The power-flow calculation did not converge.")

    for bus_id, voltage in measurements.get("bus_vm_pu", {}).items():
        if voltage < limits.voltage_min_pu or voltage > limits.voltage_max_pu:
            add("abnormal_voltage", bus_id, voltage, "high",
                f"Voltage {voltage:.3f} pu is outside configured limits.")

    for line_id, loading in measurements.get("line_loading_percent", {}).items():
        if loading > limits.line_loading_percent:
            add("line_overload", line_id, loading, "high",
                f"Line loading {loading:.1f}% exceeds its operating limit.")

    for transformer_id, loading in measurements.get("trafo_loading_percent", {}).items():
        if loading > limits.transformer_loading_percent:
            add("transformer_overload", transformer_id, loading, "high",
                f"Transformer loading {loading:.1f}% exceeds its rated limit.")

    expected_lines = {
        line["id"]: line["in_service"] for line in topology.get("lines", [])
    }
    for line_id, expected_in_service in expected_lines.items():
        actual_in_service = measurements.get("line_in_service", {}).get(line_id)
        if expected_in_service and actual_in_service is False:
            add("unexpected_line_outage", line_id, False, "high",
                "A normally available line is out of service.")

    expected_switches = {
        switch["id"]: switch["closed"] for switch in topology.get("switches", [])
    }
    for switch_id, expected_closed in expected_switches.items():
        actual_closed = measurements.get("switch_closed", {}).get(switch_id)
        if expected_closed and actual_closed is False:
            add("unexpected_switch_open", switch_id, False, "high",
                "A normally closed line switch is open.")

    for load_id in measurements.get("unsupplied_loads", []):
        add("load_unsupplied", load_id, 0.0, "high",
            "This load is not connected to an energized source.")

    if limits.short_circuit_current_ka is not None:
        for bus_id, current in measurements.get("short_circuit_ikss_ka", {}).items():
            if current > limits.short_circuit_current_ka:
                add("short_circuit_current", bus_id, current, "high",
                    "Calculated short-circuit current exceeds the configured study limit.")

    return alerts
