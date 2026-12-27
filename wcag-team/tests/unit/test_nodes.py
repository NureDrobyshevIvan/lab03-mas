"""Модульні тести детермінованих функцій."""

import re
from types import SimpleNamespace

from app.nodes import (
    MAX_DRAFTS,
    finding_issue,
    gate,
    parse_request,
    render_findings,
    render_report,
    request_issue,
)
from app.wcag import CRITERIA
from tests.fixtures import F_INPUT, HTML, finding


def test_wcag_table():
    assert len(CRITERIA) == 86
    assert "4.1.1" not in CRITERIA
    assert all(re.fullmatch(r"\d\.\d{1,2}\.\d{1,2}", c) for c in CRITERIA)


def test_parse_request():
    desc, html = parse_request(f"Опис: форма входу\nHTML:\n{HTML}")
    assert desc == "форма входу" and html == HTML
    assert parse_request("просто текст") == ("просто текст", "")


def test_request_issue():
    assert request_issue("форма входу", HTML) is None
    assert request_issue("форма входу", "") is not None
    assert request_issue("форма входу", "без тегів, але довгий текст") is not None
    assert request_issue("форма входу", "<p>" + "a" * 7000) is not None
    assert request_issue("ні", HTML) is not None


def test_finding_issue():
    assert finding_issue(F_INPUT, HTML) is None
    assert finding_issue(finding("1.1", ""), HTML) is not None  # не X.Y.Z
    assert finding_issue(finding("9.9.9", ""), HTML) is not None  # немає в WCAG
    assert finding_issue(finding("1.3.1", "<input id=x>"), HTML) is not None
    assert finding_issue(finding("1.3.1", ""), HTML) is None  # елемент відсутній


def test_gate_routes():
    ctx = SimpleNamespace(state={"drafts": 1})
    assert gate(ctx, {"decision": "APPROVE"}).actions.route == "publish"
    assert (
        gate(ctx, {"decision": "REVISE", "comments": ["a", "b"]}).actions.route
        == "revise"
    )
    assert ctx.state["feedback"] == "a\nb"
    ctx.state["drafts"] = MAX_DRAFTS
    assert gate(ctx, {"decision": "REVISE"}).actions.route == "publish"
    assert ctx.state["stop_reason"] == "max_drafts"
    assert gate(SimpleNamespace(state={"drafts": 1}), None).actions.route == "revise"


def test_render_hides_markers_and_foreign_priorities():
    f = {**F_INPUT, "by": "perceivable"}
    prio = [
        {"criterion": "1.3.1", "reason": "r1"},
        {"criterion": "2.1.1", "reason": "r2"},
    ]
    text = render_findings([f], "Підсумок", prio)
    assert "1.3.1 Info and Relationships (рівень A)" in text
    assert "r1" in text and "r2" not in text
    assert "Рішення" not in text


def test_render_report_has_decision():
    state = {
        "findings": [{**F_INPUT, "by": "perceivable"}],
        "drafts": 2,
        "stop_reason": "approved",
        "report_draft": {"decision": "APPROVE"},
    }
    assert "APPROVE, раундів аудиту: 2" in render_report(state)
