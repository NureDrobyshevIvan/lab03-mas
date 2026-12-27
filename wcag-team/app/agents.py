"""LLM-агенти команди. Модель передається параметром: у тестах її підміняють."""

from google.adk import Agent
from google.adk.models.base_llm import BaseLlm

from .schemas import AuditPart, ReportDraft

LANGUAGE = "Write all text values in Ukrainian; keep HTML snippets and criterion numbers as they are."

RULES = """
Input: the HTML fragment of one screen and a short description of it.
HTML: {html}
Description: {description}
Report only real violations that you can point to in the HTML. Copy the evidence
snippet exactly from the HTML; leave it empty only if an element is missing.
Use only WCAG 2.2 success criteria numbers (X.Y.Z). Do not invent problems:
if the screen has no violations of your principle, return an empty list.
Give at most 6 findings. Do not report problems of other principles.
Feedback from the previous round (empty on the first round; use only the
lines that start with your principle name): {feedback?}
"""


def build_agents(model: BaseLlm | str) -> dict[str, Agent]:
    perceivable = Agent(
        name="perceivable_auditor",
        model=model,
        description="Checks WCAG principle 1: perceivable.",
        instruction=f"""
ROLE: perceivable_auditor. You audit only principle 1 (Perceivable):
criteria 1.1.1-1.4.13, for example text alternatives, captions, structure
that is only visual, colour, contrast, reflow, text spacing.
{RULES}
{LANGUAGE}
""",
        output_schema=AuditPart,
        output_key="perceivable",
    )
    operable = Agent(
        name="operable_auditor",
        model=model,
        description="Checks WCAG principle 2: operable.",
        instruction=f"""
ROLE: operable_auditor. You audit only principle 2 (Operable):
criteria 2.1.1-2.5.8, for example keyboard access, focus, timing, moving
content, skip links, page title, target size, pointer gestures.
{RULES}
{LANGUAGE}
""",
        output_schema=AuditPart,
        output_key="operable",
    )
    understandable = Agent(
        name="understandable_auditor",
        model=model,
        description="Checks WCAG principle 3 and the robust criteria 4.1.2, 4.1.3.",
        instruction=f"""
ROLE: understandable_auditor. You audit principle 3 (Understandable):
criteria 3.1.1-3.3.9, for example page language, predictable behaviour,
labels and instructions, error messages, authentication. You also check
the robust criteria 4.1.2 (name, role, value) and 4.1.3 (status messages).
{RULES}
{LANGUAGE}
""",
        output_schema=AuditPart,
        output_key="understandable",
    )
    writer = Agent(
        name="report_writer",
        model=model,
        description="Summarises the findings and accepts the audit or sends it back.",
        instruction=f"""
ROLE: report_writer. You are the lead of the audit and the critic of the auditors.
HTML: {{html}}
Description: {{description}}
Findings of the three auditors (already checked by code): {{findings_json}}
Write a summary of 2-4 sentences and choose up to 5 priorities. Every priority
criterion must be one of the criteria in the findings.
Return APPROVE if the findings agree with the HTML. Return REVISE only if an
obvious violation in the HTML is missing from the findings, or a finding
contradicts the HTML. In that case give at most 5 comments, each starting with
the principle name in lower case (perceivable, operable or understandable).
Do not add new findings yourself.
{LANGUAGE}
""",
        output_schema=ReportDraft,
        output_key="report_draft",
    )
    return {
        "perceivable": perceivable,
        "operable": operable,
        "understandable": understandable,
        "writer": writer,
    }
