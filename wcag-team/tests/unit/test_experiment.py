"""Експеримент і сліпа оцінка на підмінній моделі (без API)."""

import asyncio
import csv
import json

from app.agent import build_workflow
from app.baseline import build_solo_agent
from eval import blind
from eval.run_experiment import experiment, load_requests, summarize
from tests.fixtures import APPROVE, SOLO, O, P, U, W, finding
from tests.scripted import ScriptedLlm

IMG = '<img src="logo.png">'
BTN = '<div class="btn" onclick="login()" style="background:#ccc;color:#fff">'
PASS = '<input type="password" placeholder="Пароль">'


def run_r1():
    script = {
        P: [{"findings": [finding("1.1.1", IMG)]}],
        O: [{"findings": [finding("2.1.1", BTN)]}],
        U: [{"findings": [finding("3.3.2", PASS)]}],
        W: [APPROVE],
        SOLO: [
            {
                "summary": "Є порушення.",
                "findings": [
                    finding("1.1.1", IMG),
                    finding("9.9.9", ""),
                    finding("2.1.1", "<button id=zzz>"),
                ],
                "priorities": [],
            }
        ],
    }
    model = ScriptedLlm(model="scripted", script=script)
    items = load_requests(["R1"])
    return asyncio.run(
        experiment(
            build_workflow(model), build_solo_agent(model), items, runs=1, pause=0
        )
    )


def test_requests_have_positive_and_negative():
    items = load_requests()
    assert len(items) == 5
    assert {i["kind"] for i in items} == {"positive", "negative"}


def test_experiment_metrics():
    pairs = run_r1()
    team, solo = (p[0] for p in pairs)
    assert team["system"] == "team" and team["violations"] == 3 and team["wrong"] == 0
    assert team["seeded_found"] == 3 and team["seeded_total"] == 7
    assert team["llm_calls"] == 4 and team["drafts"] == 1
    assert team["extra"] == 0 and solo["extra"] == 1
    assert solo["llm_calls"] == 1
    assert (
        solo["wrong"] == 1 and solo["ungrounded"] == 1 and solo["raw_violations"] == 3
    )


def test_finished_runs_are_skipped():
    model = ScriptedLlm(model="scripted", script={})
    items = load_requests(["R1"])
    done = (("R1", "team", 1), ("R1", "solo", 1))
    pairs = asyncio.run(
        experiment(
            build_workflow(model), build_solo_agent(model), items, pause=0, done=done
        )
    )
    assert pairs == [] and model.calls == []


def test_blind_sheet_has_no_system_markers(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    for i, (_row, rec) in enumerate(run_r1()):
        (raw / f"{i}.json").write_text(
            json.dumps(rec, ensure_ascii=False, default=str), encoding="utf-8"
        )
    monkeypatch.setattr(blind, "SHEET", tmp_path / "sheet.csv")
    monkeypatch.setattr(blind, "KEY", tmp_path / "key.csv")
    blind.make(raw)
    with open(blind.SHEET, newline="", encoding="utf-8-sig") as f:
        sheet = list(csv.DictReader(f))
    assert len(sheet) == 2
    for row in sheet:
        low = row["report"].lower()
        assert "approve" not in low and "рішення" not in low and "раунд" not in low
        assert "пріоритет" not in low
    with open(blind.KEY, newline="", encoding="utf-8-sig") as f:
        key = {r["code"]: r["system"] for r in csv.DictReader(f)}
    assert sorted(key.values()) == ["solo", "team"]


def test_summary_text():
    rows = [p[0] for p in run_r1()]
    text = summarize(rows)
    assert "team" in text and "solo" in text
