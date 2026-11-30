from pydantic import BaseModel, Field, ValidationError

from ..claude import ask_json
from .base import AgentResult

class DecisionMaker(BaseModel):
    name: str
    title: str | None = None
    is_decision_maker: bool = True


class ResearchOut(BaseModel):
    """Contract for the Research agent's output; invalid model output is discarded in favour of the heuristic."""
    summary: str = Field(min_length=1, max_length=1000)
    pain_points: list[str] = Field(default_factory=list, max_length=10)
    decision_makers: list[DecisionMaker] = Field(default_factory=list, max_length=20)


DM = ("chief", "cto", "ceo", "cfo", "vp", "head of", "director", "founder")


def research_agent(lead: dict) -> AgentResult:
    out, usage = ask_json(
        "You are a B2B research analyst. Return keys: summary, pain_points (list), decision_makers (list of {name,title}).",
        str(lead))
    try:
        out = ResearchOut.model_validate(out).model_dump() if out else None
    except ValidationError:
        out = None
    if not out:
        dms = []
        if lead.get("contact_name"):
            dms.append({"name": lead["contact_name"], "title": lead.get("contact_title"),
                        "is_decision_maker": any(k in (lead.get("contact_title") or "").lower() for k in DM)})
        pains = []
        if (lead.get("employees") or 0) >= 100:
            pains.append("Coordinating process across a growing team")
        if any("hiring" in s for s in lead.get("signals", [])):
            pains.append("Onboarding and tooling for rapid hiring")
        out = {"summary": f"{lead['company']} ({lead.get('industry') or 'unknown industry'}, "
                          f"~{lead.get('employees') or '?'} employees).",
               "pain_points": pains or ["Unknown; needs discovery"], "decision_makers": dms}
    return AgentResult(out, usage["input_tokens"], usage["output_tokens"])
