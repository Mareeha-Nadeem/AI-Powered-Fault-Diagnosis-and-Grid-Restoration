"""Power-flow runner with graceful handling of islanding and non-convergence."""

import logging
from copy import deepcopy

import pandapower as pp
from pandapower.topology import unsupplied_buses as topology_unsupplied_buses

from .faults import inject_fault as apply_fault
from .results import assemble_result, save_json
from .scenarios import apply_scenario

logger = logging.getLogger(__name__)


def _save_mysql(result: dict) -> None:
    """Persist to MySQL when available, while preserving the JSON result on failure."""
    try:
        from api import db
        from api.models import ScenarioRun
        if not db.is_database_configured():
            logger.info("MySQL not configured; result was saved as JSON only")
            return
        if db.SessionLocal is None:
            db.initialize_database()
        if db.SessionLocal is None:
            logger.warning("MySQL unavailable; result was saved as JSON only")
            return
        with db.SessionLocal() as session:
            record = ScenarioRun(scenario=result["scenario"], converged=result["converged"],
                                 result_json=result)
            session.add(record)
            session.commit()
            session.refresh(record)
            result["run_id"] = record.id
            record.result_json = result
            session.commit()
    except Exception as exc:
        logger.warning("Could not persist run to MySQL; result remains available as JSON: %s",
                       exc, exc_info=True)
        try:
            from api.db import mark_database_unavailable
            mark_database_unavailable()
        except Exception:
            logger.exception("Could not disable the failed database connection")


def _unsupplied(net: pp.pandapowerNet) -> tuple[list[str], list[str]]:
    """Return unsupplied bus and load names using pandapower topology."""
    try:
        ids = topology_unsupplied_buses(net)
        buses = set(ids)
    except Exception:
        logger.exception("Could not determine unsupplied buses")
        buses = set()
    def component_name(row, idx: int) -> str:
        """Get the component name column value, falling back to its index."""
        name = row.get("name")
        if name is None or str(name).strip() == "" or str(name).lower() == "nan":
            return str(idx)
        return str(name)

    bus_names = [component_name(row, idx) for idx, row in net.bus.iterrows()
                 if idx in buses]
    loads = [component_name(row, idx) for idx, row in net.load.iterrows()
             if row.bus in buses and row.in_service]
    return bus_names, loads


def run_scenario(net: pp.pandapowerNet, name: str, **params) -> dict:
    """Copy, mutate, and solve a scenario, persisting its stable result JSON."""
    working = deepcopy(net)
    apply_scenario(working, name, params)
    unsupplied_buses, unsupplied_loads = _unsupplied(working)
    converged = False
    try:
        pp.runpp(working, numba=False)
        converged = bool(working.converged)
    except (pp.LoadflowNotConverged, Exception) as exc:
        logger.warning("Power flow did not converge for %s: %s", name, exc)
    result = assemble_result(working, name, converged, unsupplied_buses, unsupplied_loads)
    save_json(result)
    _save_mysql(result)
    return result


def inject_fault(net: pp.pandapowerNet, fault_type: str, element_id: str) -> dict:
    """Copy, inject a supported fault, solve, and return its simulation result."""
    working = deepcopy(net)
    apply_fault(working, fault_type, element_id)
    unsupplied_buses, unsupplied_loads = _unsupplied(working)
    converged = False
    try:
        pp.runpp(working, numba=False)
        converged = bool(working.converged)
    except Exception as exc:
        logger.warning("Power flow did not converge after %s: %s", fault_type, exc)
    result = assemble_result(working, fault_type, converged, unsupplied_buses, unsupplied_loads)
    save_json(result)
    _save_mysql(result)
    return result
