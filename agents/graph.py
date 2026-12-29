# The LangGraph graph: four agents as nodes, sharing one state.
#
#   load_state -> forecast -> alert -> (report, only if one is due) -> drift -> save_logs
#
# Between runs the state lives in the Feature Store: the Forecast Ledger and the logs.
import operator
from typing import Annotated, Any, TypedDict

import common
import pandas as pd
from langgraph.graph import END, START, StateGraph

import alert_agent
import drift_agent
import forecast_agent
import report_agent
from data import load_features
from store import read_table, save_table


class State(TypedDict, total=False):
    history: Any         # feature rows
    ledger: Any          # every forecast made so far
    forecasts: Any       # forecasts for the next 24 hours
    alerts: Any          # alerts written before this run
    new_alerts: Any      # alerts written in this run
    active_hazards: list
    reports: Any
    report: str
    drift_log: Any
    # operator.add means: each agent ADDS its rows, it does not replace the others' rows
    decisions: Annotated[list, operator.add]
    calls: Annotated[list, operator.add]
    failures: Annotated[list, operator.add]


def load_state(state):
    empty = pd.DataFrame()
    return {
        "history": load_features(),
        "ledger": read_table("forecast_ledger"),
        "alerts": read_table("alerts"),
        "reports": read_table("weather_reports"),
        "drift_log": read_table("drift_log"),
        "forecasts": empty, "new_alerts": empty, "active_hazards": [],
        "decisions": [], "calls": [], "failures": [],
    }


def safe(name, agent):
    """If one agent crashes, log it and let the next agents still do their work."""
    def node(state):
        try:
            return agent(state)
        except Exception as e:
            return {"failures": [common.failure(name, "agent", f"{type(e).__name__}: {e}")]}
    return node


def after_alert(state):
    return "report" if report_agent.why_now(state) else "drift"


def save_logs(state):
    save_table("agent_decision_log", pd.DataFrame(state["decisions"]))
    save_table("agent_call_log", pd.DataFrame(state["calls"]))
    save_table("agent_failure_log", pd.DataFrame(state["failures"]))
    return {}


def build():
    graph = StateGraph(State)
    graph.add_node("load_state", load_state)
    graph.add_node("forecast", safe("forecast", forecast_agent.run))
    graph.add_node("alert", safe("alert", alert_agent.run))
    graph.add_node("report", safe("report", report_agent.run))
    graph.add_node("drift", safe("drift", drift_agent.run))
    graph.add_node("save_logs", save_logs)

    graph.add_edge(START, "load_state")
    graph.add_edge("load_state", "forecast")
    graph.add_edge("forecast", "alert")
    graph.add_conditional_edges("alert", after_alert, ["report", "drift"])
    graph.add_edge("report", "drift")
    graph.add_edge("drift", "save_logs")
    graph.add_edge("save_logs", END)
    return graph.compile()
