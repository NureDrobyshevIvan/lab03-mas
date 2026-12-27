"""Базова лінія: один агент виконує роботу всієї команди за один виклик."""

from google.adk import Agent
from google.adk.models.base_llm import BaseLlm

from .agents import LANGUAGE
from .schemas import SoloResult


def build_solo_agent(model: BaseLlm | str) -> Agent:
    return Agent(
        name="solo",
        model=model,
        instruction=f"""
ROLE: single_auditor. You are a whole accessibility team in one person.
Input: the HTML fragment of one screen and a short description of it.
Audit it against all WCAG 2.2 principles (perceivable, operable,
understandable, robust). Report only real violations that you can point
to in the HTML. Copy the evidence snippet exactly from the HTML; leave it
empty only if an element is missing. Use only WCAG 2.2 success criteria
numbers (X.Y.Z). Do not invent problems: if the screen has no violations,
return an empty list. Give at most 18 findings, a summary of 2-4 sentences
and up to 5 priorities. Every priority criterion must be in the findings.
{LANGUAGE}
""",
        output_schema=SoloResult,
        output_key="solo",
    )


def solo_findings(solo: dict) -> list[dict]:
    """Порушення базової лінії у тому ж вигляді, що й у команди (без перевірок)."""
    return [{**f, "by": "solo"} for f in (solo or {}).get("findings", [])]
