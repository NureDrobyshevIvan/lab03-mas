"""Тести оркестрації графа на підмінній моделі."""

import asyncio

from app.agent import build_workflow
from app.nodes import MAX_DRAFTS
from run_cli import run_once
from tests.fixtures import (
    APPROVE,
    F_INPUT,
    REQUEST,
    REVISE,
    O,
    P,
    U,
    W,
    finding,
    team_script,
)
from tests.scripted import ScriptedLlm


def run(script, request=REQUEST):
    model = ScriptedLlm(model="scripted", script=script)
    return asyncio.run(run_once(build_workflow(model), request)), model


def test_happy_path():
    result, model = run(team_script())
    state = result["state"]
    assert state["stop_reason"] == "approved" and state["drafts"] == 1
    assert len(state["findings"]) == 4
    assert "## Порушення (4)" in state["report"]
    assert sorted(model.calls) == sorted([P, O, U, W])


def test_auditors_run_before_writer():
    result, _ = run(team_script())
    authors = [s["author"] for s in result["trace"] if s["author"] != "wcag_team"]
    last_auditor = max(
        authors.index(n)
        for n in ("perceivable_auditor", "operable_auditor", "understandable_auditor")
    )
    assert authors.index("report_writer") > last_auditor


def test_revise_loop_then_approve():
    result, model = run(team_script(**{W: [REVISE, APPROVE]}))
    assert result["state"]["drafts"] == 2
    assert result["state"]["feedback"] == "operable: перевірте фокус"
    assert model.calls.count(P) == 2 and model.calls.count(W) == 2


def test_loop_is_bounded():
    result, model = run(team_script(**{W: [REVISE]}))
    assert result["state"]["stop_reason"] == "max_drafts"
    assert model.calls.count(W) == MAX_DRAFTS
    assert model.calls.count(O) == MAX_DRAFTS


def test_invalid_criterion_goes_back_to_authors():
    bad = {"findings": [finding("1.1", "<input")]}
    result, model = run(team_script(**{P: [bad, {"findings": [F_INPUT]}]}))
    assert model.calls.count(P) == 2
    assert model.calls.count(W) == 1
    assert result["state"]["drafts"] == 2
    assert all(f["criterion"] != "1.1" for f in result["state"]["findings"])


def test_valid_criterion_of_another_principle_is_kept():
    other = {"findings": [F_INPUT]}  # 1.3.1 від operable_auditor: критерій справжній
    result, model = run(team_script(**{O: [other]}))
    assert model.calls.count(O) == 1
    assert len(result["state"]["findings"]) == 3  # дубль 1.3.1 з тим самим фрагментом


def test_invalid_findings_are_dropped_on_last_round():
    bad = {"findings": [finding("4.1.1", "")]}  # у WCAG 2.2 цього критерію вже немає
    result, model = run(team_script(**{P: [bad]}))
    state = result["state"]
    assert model.calls.count(P) == MAX_DRAFTS
    assert state["format_issues"]
    assert "4.1.1" not in state["report"].split("## Рішення")[0]
    assert len(state["findings"]) == 3


def test_bad_request_is_rejected_without_llm():
    result, model = run({}, "форма входу без html")
    assert model.calls == []
    assert any("Запит відхилено" in s["text"] for s in result["trace"])
