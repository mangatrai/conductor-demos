"""The v5 flavors: the same wealth advisor written with different agent frameworks, all run by Orkes.

  v5a  Conductor Agents SDK (conductor.ai.agents)   one execution per chat
  v5b  OpenAI Agents SDK                            one execution per message
  v5d  LangChain (create_agent)                     one execution per message
"""
import importlib

FLAVORS = {
    "v5a": "v5.v5a.agent",
    "v5b": "v5.v5b.agent",
    "v5d": "v5.v5d.agent",
}
LABELS = {"v5a": "Conductor Agents SDK", "v5b": "OpenAI Agents SDK", "v5d": "LangChain"}
BLURBS = {  # one line each, shown on the page
    "v5a": "Written natively for Orkes: one durable execution holds the whole conversation.",
    "v5b": "A standard OpenAI Agents SDK agent, run by Orkes without changes.",
    "v5d": "An existing LangChain agent, moved onto Orkes without a rewrite.",
}


def sessions(flavor, rt, **kwargs):
    """ChatSessions for a flavor. rt is a started AgentRuntime; kwargs go to ChatSessions (e.g. store=)."""
    return importlib.import_module(FLAVORS[flavor]).sessions(rt, **kwargs)
