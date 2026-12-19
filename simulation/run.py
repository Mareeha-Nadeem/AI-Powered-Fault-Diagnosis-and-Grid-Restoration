"""Command-line entry point: python -m simulation.run --scenario normal_day."""

import argparse
import json
import logging

from grid_stub.build_grid import build_grid
from .runner import inject_fault, run_scenario


def main() -> None:
    """Parse CLI options and print the resulting JSON."""
    parser = argparse.ArgumentParser(description="Run a GridSentinel power-flow simulation")
    parser.add_argument("--scenario", default="normal_day")
    parser.add_argument("--element", help="Named line/load/transformer for scenario or fault")
    parser.add_argument("--fault", choices=("line_outage", "transformer_overload", "feeder_breaker_trip"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    net = build_grid()
    result = inject_fault(net, args.fault, args.element) if args.fault else run_scenario(
        net, args.scenario, **({"element": args.element} if args.element else {}))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
