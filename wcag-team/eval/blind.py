"""Сліпа оцінка: звіти обох систем без службових позначок, у випадковому порядку.

uv run python -m eval.blind make runs/experiment         -> eval/blind_sheet.csv, eval/blind_key.csv
(поставте оцінки 0-2 у колонці score файлу blind_sheet.csv, не відкриваючи blind_key.csv)
uv run python -m eval.blind score                        -> середні оцінки команди і одного агента
"""

import csv
import json
import random
import sys
from pathlib import Path

from app.baseline import solo_findings
from app.nodes import render_findings

HERE = Path(__file__).parent
SHEET = HERE / "blind_sheet.csv"
KEY = HERE / "blind_key.csv"
RUN = 1  # для ручної оцінки беремо перший запуск кожного запиту


def blind_text(record: dict) -> str:
    """Той самий вигляд для обох систем: без рішення, раундів, пріоритетів і автора порушення."""
    row = record["row"]
    state = record["result"]["state"]
    if row["system"] == "solo":
        solo = state.get("solo") or {}
        findings, summary = solo_findings(solo), solo.get("summary", "")
    else:
        findings = state.get("findings") or []
        summary = (state.get("report_draft") or {}).get("summary", "")
    return render_findings(findings, summary)


def make(raw_dir: Path, seed: int = 3) -> None:
    records = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(raw_dir.glob("*.json"))
    ]
    records = [r for r in records if r["row"]["run"] == RUN]
    random.Random(seed).shuffle(records)
    with (
        open(SHEET, "w", newline="", encoding="utf-8-sig") as fs,
        open(KEY, "w", newline="", encoding="utf-8-sig") as fk,
    ):
        sheet = csv.writer(fs)
        key = csv.writer(fk)
        sheet.writerow(["code", "input", "report", "score", "comment"])
        key.writerow(["code", "id", "system", "run"])
        for i, rec in enumerate(records, 1):
            code = f"B{i:02d}"
            sheet.writerow([code, rec["item"]["request"], blind_text(rec), "", ""])
            key.writerow(
                [code, rec["row"]["id"], rec["row"]["system"], rec["row"]["run"]]
            )
    print(f"{len(records)} звітів: {SHEET.name}, ключ: {KEY.name}")


def score() -> None:
    with open(KEY, newline="", encoding="utf-8-sig") as f:
        key = {r["code"]: r for r in csv.DictReader(f)}
    with open(SHEET, newline="", encoding="utf-8-sig") as f:
        marks = {r["code"]: r["score"].strip() for r in csv.DictReader(f)}
    by_system: dict[str, list[int]] = {}
    for code, mark in marks.items():
        if mark not in {"0", "1", "2"}:
            print(f"немає оцінки 0-2 для {code}")
            continue
        by_system.setdefault(key[code]["system"], []).append(int(mark))
    for system, values in sorted(by_system.items()):
        print(
            f"{system}: n={len(values)}, середня якість {sum(values) / len(values):.2f}"
        )


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "make":
        make(Path(sys.argv[2]))
    elif len(sys.argv) == 2 and sys.argv[1] == "score":
        score()
    else:
        print(__doc__)
