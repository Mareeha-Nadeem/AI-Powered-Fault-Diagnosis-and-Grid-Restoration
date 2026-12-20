"""Command-line entry point: python -m simulation.run --scenario normal_day."""

import argparse
import json
import logging

from grid_stub.build_grid import build_grid
from .runner import inject_fault, run_scenario
from .short_circuit import run_short_circuit_study


def main() -> None:
    """Parse CLI options and print the resulting JSON."""
    parser = argparse.ArgumentParser(
        description="Run a distribution-grid power-flow simulation",
    )
    parser.add_argument("--scenario", default="normal_day")
    parser.add_argument("--element", help="Named line/load/transformer for scenario or fault")
    parser.add_argument("--factor", type=float, help="Load scaling factor for supported scenarios")
    parser.add_argument("--hour", type=int, help="Hour for the time_based_load scenario (0-23)")
    parser.add_argument("--voltage-pu", type=float,
                        help="External-grid voltage for the abnormal_voltage scenario")
    parser.add_argument("--fault", choices=("line_outage", "transformer_overload", "feeder_breaker_trip"))
    parser.add_argument("--short-circuit-bus", help="Run a three-phase short-circuit study at a named bus")
    parser.add_argument("--short-circuit-case", choices=("max", "min"), default="max")
    args = parser.parse_args()
    if args.fault and not args.element:
        parser.error("--fault requires --element")
    if args.fault and args.short_circuit_bus:
        parser.error("--fault and --short-circuit-bus cannot be used together")
    logging.basicConfig(level=logging.INFO)
    net = build_grid()
    if args.short_circuit_bus:
        result = run_short_circuit_study(
            net, args.short_circuit_bus, case=args.short_circuit_case,
        )
    elif args.fault:
        result = inject_fault(net, args.fault, args.element)
    else:
        params = {}
        if args.element:
            params["element"] = args.element
        if args.factor is not None:
            params["factor"] = args.factor
        if args.hour is not None:
            params["hour"] = args.hour
        if args.voltage_pu is not None:
            params["voltage_pu"] = args.voltage_pu
        result = run_scenario(net, args.scenario, **params)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
