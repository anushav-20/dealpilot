from ..claude import ask_json
from .base import AgentResult

DM = ("chief", "cto", "ceo", "cfo", "vp", "head of", "director", "founder")


def research_agent(lead: dict) -> AgentResult:
    out, usage = ask_json(
        "You are a B2B research analyst. Return keys: summary, pain_points (list), decision_makers (list of {name,title}).",
        str(lead))
    if not out or "summary" not in out:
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
