import os
from typing import TypedDict, List
from langgraph.graph import StateGraph, END
from langchain_google_genai import ChatGoogleGenerativeAI
from backend.mcp_server import (
    query_hospital_capacity,
    check_available_ambulances,
    inspect_soc_threat_signals,
)


class AgentState(TypedDict):
    input_text: str
    domain: str
    tool_output: dict
    steps: List[dict]
    final_plan: str


def _get_llm():
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        return None
    return ChatGoogleGenerativeAI(
        model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        api_key=api_key,
        temperature=0,
    )


def triage_router(state: AgentState) -> AgentState:
    text = state["input_text"]
    soc_check = inspect_soc_threat_signals.fn(text) if hasattr(inspect_soc_threat_signals, "fn") else inspect_soc_threat_signals(text)
    domain = "SOC_SECURITY" if soc_check["threat_detected"] else "MEDICAL_EMERGENCY"

    llm = _get_llm()
    msg = f"Classified as {domain} using indicator scan."
    if llm:
        resp = llm.invoke(
            f"Classify this incident strictly as SOC_SECURITY or MEDICAL_EMERGENCY and give a 1-line reason: {text}"
        )
        content = resp.content if isinstance(resp.content, str) else str(resp.content)
        domain = "SOC_SECURITY" if "SOC_SECURITY" in content.upper() else "MEDICAL_EMERGENCY"
        msg = content

    return {
        **state,
        "domain": domain,
        "tool_output": {"soc_check": soc_check},
        "steps": state["steps"] + [{"agent": "Triage & Router Agent", "message": msg}],
    }


def resource_or_soc_agent(state: AgentState) -> AgentState:
    if state["domain"] == "SOC_SECURITY":
        data = state["tool_output"]["soc_check"]
        msg = f"SOC Threat Level: {data['severity']} | Indicators: {data['matched_indicators']}"
        out = {**state["tool_output"], "recommended_actions": ["Isolate affected node", "Rotate API credentials", "Capture audit snapshot"]}
    else:
        hosp_fn = query_hospital_capacity.fn if hasattr(query_hospital_capacity, "fn") else query_hospital_capacity
        amb_fn = check_available_ambulances.fn if hasattr(check_available_ambulances, "fn") else check_available_ambulances
        hospitals = hosp_fn("Trauma ICU", 3)
        ambs = amb_fn(3)
        out = {**state["tool_output"], "top_hospitals": hospitals, "available_ambulances": ambs}
        msg = f"Fetched {len(hospitals)} Trauma ICU hospitals and {len(ambs)} free ambulances via MCP tools."

    return {
        **state,
        "tool_output": out,
        "steps": state["steps"] + [{"agent": "MCP Tool Execution Agent", "message": msg}],
    }


def commander_planner(state: AgentState) -> AgentState:
    llm = _get_llm()
    if llm:
        resp = llm.invoke(
            f"You are an autonomous Command & SOC Commander. Domain: {state['domain']}. "
            f"Event: {state['input_text']}. Tool data: {state['tool_output']}. "
            f"Give a concise 3-step action plan requiring HITL approval before irreversible actions."
        )
        plan = resp.content if isinstance(resp.content, str) else str(resp.content)
    else:
        plan = f"[{state['domain']}] Review tool output and approve action in HITL console."

    return {
        **state,
        "final_plan": plan,
        "steps": state["steps"] + [{"agent": "Autonomous Commander Agent", "message": plan}],
    }


graph = StateGraph(AgentState)
graph.add_node("triage_router", triage_router)
graph.add_node("resource_or_soc_agent", resource_or_soc_agent)
graph.add_node("commander_planner", commander_planner)

graph.set_entry_point("triage_router")
graph.add_edge("triage_router", "resource_or_soc_agent")
graph.add_edge("resource_or_soc_agent", "commander_planner")
graph.add_edge("commander_planner", END)

aegis_graph = graph.compile()
