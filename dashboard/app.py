"""Streamlit dashboard for AI-powered fault diagnosis and grid restoration."""

import sys
from pathlib import Path

import networkx as nx
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.config import AgentSettings
from detection.rule_engine import DetectionLimits, detect_faults
from evaluation.metrics import event_evaluation
from grid_stub.build_grid import build_grid
from orchestration.workflow import (
    approve_and_apply_restoration,
    reject_restoration,
    run_agent_workflow,
    simulate_fault_event,
)
from rag.store import KnowledgeStore
from simulation.results import RESULT_DIR
from simulation.runner import run_scenario
from simulation.short_circuit import run_short_circuit_study
from simulation.topology import network_topology

st.set_page_config(
    page_title="AI-Powered Fault Diagnosis and Grid Restoration",
    page_icon="⚡",
    layout="wide",
)


@st.cache_resource
def base_network():
    return build_grid()


@st.cache_resource
def knowledge_store():
    return KnowledgeStore()


def network_figure(net, measurements: dict | None = None):
    topology = network_topology(net)
    graph = nx.Graph()
    graph.add_nodes_from(range(len(net.bus)))
    for line in topology["lines"]:
        from_id = next(
            idx for idx, row in net.bus.iterrows()
            if str(row["name"]) == line["from_bus"]
        )
        to_id = next(
            idx for idx, row in net.bus.iterrows()
            if str(row["name"]) == line["to_bus"]
        )
        graph.add_edge(int(from_id), int(to_id))
    positions = nx.spring_layout(graph, seed=33, k=1.1, iterations=80)
    figure = go.Figure()
    statuses = (measurements or {}).get("line_in_service", {})
    loadings = (measurements or {}).get("line_loading_percent", {})
    for line in topology["lines"]:
        start = next(
            idx for idx, row in net.bus.iterrows()
            if str(row["name"]) == line["from_bus"]
        )
        end = next(
            idx for idx, row in net.bus.iterrows()
            if str(row["name"]) == line["to_bus"]
        )
        active = statuses.get(line["id"], line["in_service"])
        color = "#18a878" if active else "#8795a1"
        if statuses and line["in_service"] and not active:
            color = "#e5484d"
        figure.add_trace(go.Scatter(
            x=[positions[int(start)][0], positions[int(end)][0], None],
            y=[positions[int(start)][1], positions[int(end)][1], None],
            mode="lines",
            line={"color": color, "width": 2},
            hoverinfo="text",
            text=[
                f"{line['id']} · {loadings.get(line['id'], 'N/A')}% loading",
                f"{line['id']} · {loadings.get(line['id'], 'N/A')}% loading",
                "",
            ],
            showlegend=False,
        ))

    voltage = (measurements or {}).get("bus_vm_pu", {})
    bus_names = [str(row["name"]) for _, row in net.bus.iterrows()]
    figure.add_trace(go.Scatter(
        x=[positions[int(idx)][0] for idx in net.bus.index],
        y=[positions[int(idx)][1] for idx in net.bus.index],
        mode="markers+text",
        text=bus_names,
        textposition="top center",
        textfont={"size": 9},
        marker={
            "size": 15,
            "color": [voltage.get(name, 1.0) for name in bus_names],
            "colorscale": "RdYlGn",
            "cmin": 0.85,
            "cmax": 1.05,
            "colorbar": {"title": "Voltage (pu)"},
            "line": {"color": "#ffffff", "width": 1},
        },
        hovertemplate="%{text}<br>Voltage: %{marker.color:.3f} pu<extra></extra>",
        showlegend=False,
    ))
    figure.update_layout(
        height=680,
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
        plot_bgcolor="#f7fafc",
        paper_bgcolor="#ffffff",
        xaxis={"visible": False},
        yaxis={"visible": False, "scaleanchor": "x", "scaleratio": 1},
    )
    return figure


def measurement_summary(measurements: dict) -> None:
    voltage = measurements.get("bus_vm_pu", {})
    lines = measurements.get("line_loading_percent", {})
    transformers = measurements.get("trafo_loading_percent", {})
    columns = st.columns(4)
    columns[0].metric("Power flow", "Converged" if measurements.get("converged") else "Failed")
    columns[1].metric(
        "Voltage range",
        f"{min(voltage.values()):.3f}–{max(voltage.values()):.3f} pu" if voltage else "N/A",
    )
    columns[2].metric(
        "Peak line loading",
        f"{max(lines.values()):.1f}%" if lines else "N/A",
    )
    columns[3].metric(
        "Peak transformer loading",
        f"{max(transformers.values()):.1f}%" if transformers else "N/A",
    )


def main():
    net = base_network()
    topology = network_topology(net)
    limits = DetectionLimits(
        voltage_min_pu=st.sidebar.number_input(
            "Minimum voltage (pu)", min_value=0.5, max_value=1.0, value=0.89, step=0.01,
        ),
        voltage_max_pu=st.sidebar.number_input(
            "Maximum voltage (pu)", min_value=1.0, max_value=1.5, value=1.05, step=0.01,
        ),
        line_loading_percent=st.sidebar.number_input(
            "Line loading limit (%)", min_value=1.0, max_value=300.0, value=100.0,
        ),
        transformer_loading_percent=st.sidebar.number_input(
            "Transformer loading limit (%)", min_value=1.0, max_value=300.0, value=100.0,
        ),
    )

    st.title("AI-Powered Fault Diagnosis and Grid Restoration")
    st.caption(
        "IEEE 33-bus distribution feeder model · Rule-based fault detection · "
        "AI-assisted recommendations · deterministic electrical validation"
    )

    settings = AgentSettings.from_env()
    st.sidebar.subheader("Services")
    st.sidebar.write("LLM:", "Configured" if settings.configured else "Not configured")
    if not settings.configured:
        st.sidebar.caption("Set LLM_API_KEY in a local .env file to enable AI agents.")

    with st.sidebar.expander("Run a normal operating scenario"):
        scenario = st.selectbox("Scenario", [
            "normal_day", "peak_evening", "sudden_spike",
            "transformer_overload", "abnormal_voltage", "time_based_load",
        ])
        scenario_params = {}
        if scenario == "sudden_spike":
            scenario_params["element"] = st.selectbox(
                "Load", [row["id"] for row in topology["loads"]]
            )
        if scenario == "transformer_overload":
            scenario_params["element"] = st.selectbox(
                "Transformer", [row["id"] for row in topology["transformers"]]
            )
        if scenario == "abnormal_voltage":
            scenario_params["voltage_pu"] = st.slider(
                "Source voltage (pu)", min_value=0.5, max_value=1.0, value=0.9,
            )
        if scenario == "time_based_load":
            scenario_params["hour"] = st.slider("Hour of day", 0, 23, 12)
        if st.button("Run operating scenario", width="stretch"):
            result = run_scenario(net, scenario, **scenario_params)
            result["scenario"] = "operating_measurements"
            st.session_state["measurements"] = result
            st.session_state["alerts"] = detect_faults(result, topology, limits)
            st.session_state.pop("event", None)
            st.session_state.pop("faulted_net", None)
            st.session_state.pop("agent_workflow", None)
            st.session_state.pop("restored", None)
            st.session_state.pop("decision", None)

    with st.sidebar.expander("Inject a simulated fault"):
        fault_type = st.selectbox(
            "Fault type", ["line_outage", "transformer_overload", "feeder_breaker_trip"]
        )
        if fault_type == "line_outage":
            options = [row["id"] for row in topology["lines"] if not row["id"].startswith("TIE")]
        elif fault_type == "transformer_overload":
            options = [row["id"] for row in topology["transformers"]]
        else:
            options = [row["id"] for row in topology["switches"]]
        element_id = st.selectbox("Affected component", options)
        if st.button("Simulate fault + detect", type="primary", width="stretch"):
            event, faulted_net = simulate_fault_event(net, fault_type, element_id, limits)
            st.session_state["event"] = event
            st.session_state["faulted_net"] = faulted_net
            st.session_state["measurements"] = event["measurements"]
            st.session_state["alerts"] = event["alerts"]
            st.session_state.pop("agent_workflow", None)
            st.session_state.pop("restored", None)
            st.session_state.pop("decision", None)

    with st.sidebar.expander("Run a short-circuit study"):
        study_bus = st.selectbox("Study bus", [row["id"] for row in topology["buses"]])
        study_case = st.selectbox("Study case", ["max", "min"])
        current_limit = st.number_input(
            "Current alert limit (kA)", min_value=0.01, max_value=100.0, value=1.0,
        )
        if st.button("Calculate 3-phase short circuit"):
            result = run_short_circuit_study(net, study_bus, case=study_case)
            st.session_state["short_circuit_study"] = result
            study_measurements = {
                "short_circuit_ikss_ka": {result["bus"]: result["ikss_ka"]},
            }
            study_limits = DetectionLimits(
                short_circuit_current_ka=current_limit,
            )
            st.session_state["short_circuit_alerts"] = detect_faults(
                study_measurements, topology, study_limits,
            )

    current_measurements = st.session_state.get("measurements", {})
    current_alerts = st.session_state.get("alerts", [])
    tabs = st.tabs([
        "Network overview", "Live measurements", "Fault monitoring",
        "AI analysis", "Restoration simulation",
    ])

    with tabs[0]:
        if current_measurements:
            measurement_summary(current_measurements)
        else:
            st.info("Run an operating scenario or inject a simulated fault from the sidebar.")
        st.plotly_chart(
            network_figure(net, current_measurements),
            width="stretch",
        )
        st.caption(
            f"{len(topology['buses']) - 1} feeder buses + source bus · "
            f"{len(topology['lines'])} lines · {len(topology['loads'])} loads · "
            f"{len(topology['transformers'])} source transformer"
        )

    with tabs[1]:
        if not current_measurements:
            st.info("No measurements yet.")
        else:
            measurement_summary(current_measurements)
            first, second = st.columns(2)
            first.subheader("Bus voltage")
            first.bar_chart(current_measurements.get("bus_vm_pu", {}))
            second.subheader("Line loading")
            second.bar_chart(current_measurements.get("line_loading_percent", {}))
            st.subheader("Component measurements")
            st.json({
                "bus_voltage_pu": current_measurements.get("bus_vm_pu", {}),
                "bus_angle_degree": current_measurements.get("bus_va_degree", {}),
                "line_current_ka": current_measurements.get("line_current_ka", {}),
                "line_loading_percent": current_measurements.get("line_loading_percent", {}),
                "transformer_loading_percent":
                    current_measurements.get("trafo_loading_percent", {}),
                "load_p_mw": current_measurements.get("load_p_mw", {}),
                "load_q_mvar": current_measurements.get("load_q_mvar", {}),
                "total_losses_mw": current_measurements.get("total_losses_mw"),
            })
        study = st.session_state.get("short_circuit_study")
        if study:
            st.subheader("IEC 60909 short-circuit study")
            st.json(study)
            st.dataframe(
                st.session_state.get("short_circuit_alerts", []),
                width="stretch",
                hide_index=True,
            )

    with tabs[2]:
        st.subheader("Rule-based alerts")
        if current_alerts:
            display_alerts = [
                {**alert, "observed_value": str(alert["observed_value"])}
                for alert in current_alerts
            ]
            st.dataframe(display_alerts, width="stretch", hide_index=True)
        else:
            st.success("No configured rule thresholds were breached.")
        event = st.session_state.get("event")
        if event:
            with st.expander("Separate ground-truth evaluation (not provided to agents)"):
                truth = event["ground_truth"]
                st.json(truth)
                workflow = st.session_state.get("agent_workflow")
                if workflow:
                    restored = st.session_state.get("restored")
                    st.json(event_evaluation(
                        event,
                        workflow,
                        restored["result"] if restored else None,
                    ))

    with tabs[3]:
        st.subheader("Agent analysis")
        event = st.session_state.get("event")
        if not event:
            st.info("Inject a simulated fault first to run the four-agent workflow.")
        elif not settings.configured:
            st.info(
                "AI diagnosis, impact, planning, and safety-review agents are disabled until "
                "LLM_API_KEY is configured. Rule-based detection and simulation work offline."
            )
        else:
            retries = st.slider("Maximum planning revisions", 0, 3, 2)
            if st.button("Run diagnosis → impact → plan → safety review", type="primary"):
                st.session_state.pop("agent_workflow", None)
                progress = st.status("Preparing agent workflow...", expanded=True)

                def report_progress(message: str) -> None:
                    if "waiting for model response" in message:
                        message = (
                            f"{message} (timeout: {settings.timeout_seconds}s)"
                        )
                    progress.write(message)
                    progress.update(label=message, state="running", expanded=True)

                try:
                    workflow_result = run_agent_workflow(
                        net,
                        event,
                        st.session_state["faulted_net"],
                        knowledge=knowledge_store(),
                        max_retries=retries,
                        limits=limits,
                        progress_callback=report_progress,
                    )
                except RuntimeError as exc:
                    progress.update(
                        label="Agent workflow stopped with an error",
                        state="error",
                        expanded=True,
                    )
                    st.error(str(exc))
                else:
                    st.session_state["agent_workflow"] = workflow_result
                    progress.update(
                        label="Agent workflow complete",
                        state="complete",
                        expanded=True,
                    )
        workflow = st.session_state.get("agent_workflow")
        if workflow:
            for key, title in (
                ("diagnosis", "Diagnosis"),
                ("impact_analysis", "Impact analysis"),
                ("restoration_plan", "Restoration proposal"),
                ("safety_review", "Safety review"),
            ):
                with st.expander(title, expanded=key == "diagnosis"):
                    agent_result = workflow[key]
                    if "output" in agent_result:
                        st.json(agent_result["output"])
                    else:
                        st.json({
                            field: value
                            for field, value in agent_result.items()
                            if field not in {"references", "knowledge_status"}
                        })
                    references = agent_result.get("references", [])
                    if references:
                        st.caption("Retrieved engineering sources")
                        st.dataframe(
                            [
                                {
                                    "title": reference.get("title"),
                                    "source": (
                                        reference.get("source_url")
                                        or reference.get("source")
                                    ),
                                    "category": reference.get("category"),
                                    "page": reference.get("page_number"),
                                    "similarity": round(reference.get("score", 0), 4),
                                }
                                for reference in references
                            ],
                            width="stretch",
                            hide_index=True,
                        )
                    elif agent_result.get("knowledge_status") in {
                        "no_relevant_sources", "unavailable",
                    }:
                        st.info(
                            "No relevant engineering source was retrieved; treat the agent's "
                            "engineering conclusions as unsupported."
                        )
            st.subheader("Deterministic Pandapower validation")
            st.json(workflow["validation"])

    with tabs[4]:
        workflow = st.session_state.get("agent_workflow")
        if not workflow:
            st.info("Run the AI workflow to generate a proposed restoration plan.")
        elif not workflow.get("validation", {}).get("valid"):
            st.error("Plan was not validated. It cannot be approved or applied.")
        else:
            st.success("Plan passed modeled electrical and topology constraints.")
            st.json(workflow["restoration_plan"]["proposed_action"])
            st.warning(
                "Human approval is required. Approval applies only to a temporary simulated "
                "network copy; no real switching is possible."
            )
            approved = st.checkbox("I approve this simulated restoration")
            approve_col, reject_col = st.columns(2)
            if approve_col.button("Approve and apply to simulation", disabled=not approved):
                st.session_state["restored"] = approve_and_apply_restoration(
                    st.session_state["faulted_net"], workflow, human_approved=approved,
                )
                st.session_state["decision"] = "approved"
            if reject_col.button("Reject proposed plan"):
                reject_restoration(workflow)
                st.session_state["decision"] = "rejected"
            restored = st.session_state.get("restored")
            if restored:
                st.success("Approved operations were applied to the simulation.")
                measurement_summary(restored["result"])
                st.json(restored["result"])
                st.plotly_chart(
                    network_figure(restored["network"], restored["result"]),
                    width="stretch",
                )
            elif st.session_state.get("decision") == "rejected":
                st.info("The plan was rejected. No simulated switching operations were applied.")

    st.caption(f"Simulation records are written to `{RESULT_DIR}` as JSON.")


if __name__ == "__main__":
    main()
