"""FastAPI endpoints for the independent simulation service."""

import logging

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from grid_stub.build_grid import build_grid
from simulation.runner import inject_fault, run_scenario
from simulation.scenarios import SCENARIOS
from .db import Base, SessionLocal, engine
from .models import ScenarioRun

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
app = FastAPI(title="GridSentinel Simulation API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"], allow_credentials=False)
GRID = build_grid()
if engine is not None:
    Base.metadata.create_all(engine)


class SimulateRequest(BaseModel):
    scenario: str
    params: dict = Field(default_factory=dict)


class FaultRequest(BaseModel):
    fault_type: str
    element_id: str


def get_db():
    """Yield an optional database session."""
    if SessionLocal is None:
        yield None
        return
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _persist(result: dict, db: Session | None) -> dict:
    """Return a completed result; the runner owns persistence for every entry point."""
    return result


@app.get("/health")
def health() -> dict:
    """Return service health and database configuration state."""
    return {"status": "ok", "database_configured": SessionLocal is not None}


@app.get("/topology")
def topology() -> dict:
    """Return the grid topology with component names instead of dataframe indices."""
    def component_name(table: str, idx: int) -> str:
        """Resolve a component name, falling back to its index when unnamed."""
        value = getattr(GRID, table).at[idx, "name"]
        if value is None or str(value).strip() == "" or str(value).lower() == "nan":
            return str(idx)
        return str(value)

    def bus_name(idx: int) -> str:
        return component_name("bus", idx)

    def switch_element_name(row) -> str:
        table_by_type = {"l": "line", "t": "trafo", "b": "bus"}
        table = table_by_type.get(str(row.et).lower())
        return component_name(table, row.element) if table else str(row.element)

    buses = [{"id": component_name("bus", idx), "vn_kv": float(row.vn_kv),
              "in_service": bool(row.in_service)}
             for idx, row in GRID.bus.iterrows()]
    lines = [{"id": component_name("line", idx), "from_bus": bus_name(row.from_bus),
              "to_bus": bus_name(row.to_bus), "length_km": float(row.length_km),
              "in_service": bool(row.in_service)}
             for idx, row in GRID.line.iterrows()]
    trafos = [{"id": component_name("trafo", idx), "hv_bus": bus_name(row.hv_bus),
               "lv_bus": bus_name(row.lv_bus), "sn_mva": float(row.sn_mva),
               "in_service": bool(row.in_service)}
              for idx, row in GRID.trafo.iterrows()]
    loads = [{"id": component_name("load", idx), "bus": bus_name(row.bus),
              "p_mw": float(row.p_mw), "q_mvar": float(row.q_mvar),
              "in_service": bool(row.in_service)}
             for idx, row in GRID.load.iterrows()]
    switches = [{"id": component_name("switch", idx), "bus": bus_name(row.bus),
                 "element": switch_element_name(row), "element_type": str(row.et),
                 "closed": bool(row.closed)}
                for idx, row in GRID.switch.iterrows()]
    return {"buses": buses, "lines": lines, "trafos": trafos,
            "loads": loads, "switches": switches}


@app.get("/scenarios")
def scenarios() -> dict:
    """List supported scenario names."""
    return {"scenarios": list(SCENARIOS)}


@app.post("/simulate")
def simulate(request: SimulateRequest, db: Session | None = Depends(get_db)) -> dict:
    """Run a named scenario from the base grid."""
    try:
        result = run_scenario(GRID, request.scenario, **request.params)
        return _persist(result, db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/inject-fault")
def fault(request: FaultRequest, db: Session | None = Depends(get_db)) -> dict:
    """Inject a supported fault into a fresh copy of the base grid."""
    try:
        result = inject_fault(GRID, request.fault_type, request.element_id)
        return _persist(result, db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/runs")
def runs(limit: int = 50, db: Session | None = Depends(get_db)) -> dict:
    """List recent persisted runs."""
    if db is None:
        raise HTTPException(status_code=503, detail="MySQL is not configured")
    records = db.query(ScenarioRun).order_by(ScenarioRun.id.desc()).limit(min(max(limit, 1), 500)).all()
    return {"runs": [{"id": row.id, "scenario": row.scenario,
                       "timestamp": row.timestamp.isoformat(), "converged": row.converged}
                      for row in records]}


@app.get("/runs/{run_id}")
def get_run(run_id: int, db: Session | None = Depends(get_db)) -> dict:
    """Return one stored run and its result JSON."""
    if db is None:
        raise HTTPException(status_code=503, detail="MySQL is not configured")
    row = db.get(ScenarioRun, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Run not found")
    result = dict(row.result_json)
    result["run_id"] = row.id
    return result
