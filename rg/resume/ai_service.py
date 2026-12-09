"""AI tasks: improve resume sections and analyse job descriptions."""
from . import ollama_client as llm
from .ats import clean_keywords, fallback_keywords
from .grounding import TASKS, apply_ai
from .prompts import build_improve_prompt, build_jd_prompt


def improve(doc, tasks, keywords=None):
    """Return {'patch', 'warnings', 'extras'} for the requested sections."""
    tasks = [t for t in tasks if t in TASKS]
    if not tasks:
        raise llm.AIError("Unknown section.")
    ai = llm.ask_json(build_improve_prompt(doc, tasks, keywords or []))
    patch, warnings, extras = apply_ai(doc, ai, tasks)
    if not patch:
        raise llm.InvalidAIResponse(
            "The AI could not improve this section from the details you gave. "
            "Add a little more detail and try again.")
    return {"patch": patch, "warnings": warnings, "extras": extras}


def analyze_jd(doc, jd_text):
    """Extract JD keywords with the model; fall back to a built-in vocabulary."""
    try:
        data = clean_keywords(llm.ask_json(build_jd_prompt(doc, jd_text)))
        if data["technical_skills"] or data["soft_skills"] or data["industry_keywords"]:
            return data, "ai"
    except (llm.InvalidAIResponse, llm.AITimeout):
        pass
    return fallback_keywords(jd_text), "fallback"
