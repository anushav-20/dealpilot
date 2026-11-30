"""LangGraph orchestration: research -> qualification -> (qualified? outreach -> proposal -> crm) -> END.
Every node is wrapped with retry + metering, and writes a Step row."""
from typing import TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy.orm import Session

from .agents.base import run_with_retry
from .agents.crm import crm_agent
from .agents.outreach import outreach_agent
from .agents.proposal import proposal_agent
from .agents.qualification import qualification_agent
from .agents.research import research_agent
from .claude import usage_cost
from .models import Step


class State(TypedDict, total=False):
    lead: dict
    research: dict
    qualification: dict
    outreach: dict
    proposal: dict
    crm: dict
    failed: str


def build_graph(db: Session, run_id: int, retries: int = 3, overrides: dict | None = None):
    agents = {"research": research_agent, "qualification": qualification_agent, "outreach": outreach_agent,
              "proposal": proposal_agent, "crm": crm_agent, **(overrides or {})}
    args = {
        "research": lambda s: (s["lead"],),
        "qualification": lambda s: (s["lead"], s["research"]),
        "outreach": lambda s: (s["lead"], s["research"], s["qualification"]),
        "proposal": lambda s: (s["lead"], s["research"], s["qualification"]),
        "crm": lambda s: (s["lead"], s["research"], s["qualification"]),
    }

    def node(name):
        def _run(state: State) -> State:
            if state.get("failed"):
                return {}
            res, attempts, ms, err = run_with_retry(agents[name], *args[name](state), attempts=retries)
            db.add(Step(run_id=run_id, agent=name, status="ok" if res else "failed", attempts=attempts,
                        duration_ms=ms, input_tokens=res.input_tokens if res else 0,
                        output_tokens=res.output_tokens if res else 0,
                        cost_usd=usage_cost(res.input_tokens, res.output_tokens) if res else 0, error=err))
            db.flush()
            return {name: res.output} if res else {"failed": f"{name}: {err}"}
        return _run

    g = StateGraph(State)
    for n in agents:
        g.add_node(n, node(n))
    g.set_entry_point("research")
    g.add_edge("research", "qualification")
    g.add_conditional_edges("qualification", lambda s: "outreach" if s.get("qualification", {}).get("qualified") and not s.get("failed") else "crm")
    g.add_edge("outreach", "proposal")
    g.add_edge("proposal", "crm")
    g.add_edge("crm", END)
    return g.compile()
