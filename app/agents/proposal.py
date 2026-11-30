from ..claude import ask
from .base import AgentResult


def proposal_agent(lead: dict, research: dict, qualification: dict) -> AgentResult:
    reqs = research.get("pain_points", [])
    sections = {
        "Executive summary": f"Proposal for {lead['company']} addressing: {', '.join(reqs)}.",
        "Requirements": reqs,
        "Recommended solution": ["Core platform", "Onboarding & integration package"]
        + (["Enterprise tier"] if (lead.get("employees") or 0) >= 500 else []),
        "Next steps": ["Discovery call", "Pilot scope", "Commercial review"],
    }
    text, usage = ask("Write a short markdown proposal with the given sections.", f"{lead}\n{sections}")
    md = text or "\n\n".join(f"## {k}\n" + (v if isinstance(v, str) else "\n".join(f"- {i}" for i in v))
                             for k, v in sections.items())
    return AgentResult({"sections": sections, "markdown": md}, usage["input_tokens"], usage["output_tokens"])
