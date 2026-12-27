"""Мультиагентна система «Аудит доступності екрана (WCAG 2.2)» на графі ADK 2.x."""

import os

from google.adk import Workflow
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.models.base_llm import BaseLlm
from google.adk.workflow import JoinNode
from google.genai import types

from .agents import build_agents
from .nodes import check_findings, gate, intake, publish, reject

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
MAX_CONCURRENCY = 3


def build_workflow(model: BaseLlm | str) -> Workflow:
    a = build_agents(model)
    audits = JoinNode(name="audits")  # чекає на всі три гілки
    trio = (a["perceivable"], a["operable"], a["understandable"])
    return Workflow(
        name="wcag_team",
        max_concurrency=MAX_CONCURRENCY,
        edges=[
            ("START", intake),
            (intake, {"ok": trio, "reject": reject}),
            (a["perceivable"], audits),
            (a["operable"], audits),
            (a["understandable"], audits),
            (audits, check_findings),
            (check_findings, {"ok": a["writer"], "fix": trio}),
            (a["writer"], gate),
            (gate, {"revise": trio, "publish": publish}),
        ],
    )


root_agent = build_workflow(
    Gemini(model=MODEL, retry_options=types.HttpRetryOptions(attempts=3))
)

app = App(root_agent=root_agent, name="app")
