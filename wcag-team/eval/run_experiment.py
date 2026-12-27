"""Експеримент: команда аудиторів проти одного агента на тих самих запитах.

uv run python -m eval.run_experiment --runs 3            -> eval/results.csv
uv run python -m eval.run_experiment --ids R1,R2 --systems team
uv run python -m eval.run_experiment --summary           (без запусків моделі)

Кожен запуск одразу дописується до results.csv, повна відповідь лежить у runs/experiment/.
Якщо експеримент перервався, та сама команда продовжить його з наступного запуску.
"""

import argparse
import asyncio
import csv
import json
from pathlib import Path

from app.baseline import solo_findings
from app.nodes import CRITERION, norm
from app.wcag import CRITERIA
from run_cli import run_once

HERE = Path(__file__).parent
RAW = Path("runs/experiment")
FIELDS = [
    "id",
    "kind",
    "system",
    "run",
    "violations",
    "raw_violations",
    "wrong",
    "ungrounded",
    "seeded_found",
    "seeded_total",
    "extra",
    "drafts",
    "stop_reason",
    "llm_calls",
    "tokens",
    "seconds",
]


def load_requests(ids: list[str] | None = None) -> list[dict]:
    expected = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    items = []
    for path in sorted((HERE / "inputs").glob("R*.txt")):
        if ids and path.stem not in ids:
            continue
        items.append(
            {
                "id": path.stem,
                "request": path.read_text(encoding="utf-8"),
                **expected[path.stem],
            }
        )
    return items


def final_findings(system: str, state: dict) -> tuple[list[dict], list[dict]]:
    """(що побачить користувач, що сказали моделі до фільтрів)"""
    if system == "solo":
        found = solo_findings(state.get("solo") or {})
        return found, found
    return state.get("findings") or [], state.get("raw_findings") or []


def metrics(item: dict, system: str, run: int, result: dict) -> dict:
    state = result["state"]
    final, raw = final_findings(system, state)
    html = norm(item["request"].split("HTML:", 1)[-1])
    wrong = sum(
        1
        for f in raw
        if not CRITERION.match(str(f.get("criterion", "")).strip())
        or str(f["criterion"]).strip() not in CRITERIA
    )
    ungrounded = sum(
        1 for f in raw if f.get("evidence") and norm(f["evidence"]) not in html
    )
    found = {f["criterion"] for f in final}
    return {
        "id": item["id"],
        "kind": item["kind"],
        "system": system,
        "run": run,
        "violations": len(final),
        "raw_violations": len(raw),
        "wrong": wrong,
        "ungrounded": ungrounded,
        "seeded_found": len(found & set(item["seeded"])),
        "seeded_total": len(item["seeded"]),
        "extra": len(found - set(item["seeded"])),
        "drafts": state.get("drafts", 1),
        "stop_reason": state.get("stop_reason", "single call"),
        "llm_calls": sum(result["llm_calls"].values()),
        "tokens": sum(result["tokens"].values()),
        "seconds": result["seconds"],
    }


async def experiment(
    team,
    solo,
    items: list[dict],
    runs: int = 1,
    pause: float = 4.0,
    systems: tuple[str, ...] = ("team", "solo"),
    done: tuple = (),
    save=None,
) -> list[tuple[dict, dict]]:
    """Повертає пари (рядок метрик, повний запис запуску)."""
    out = []
    agents = {"team": team, "solo": solo}
    for item in items:
        for k in range(1, runs + 1):
            for system in systems:
                if (item["id"], system, k) in done:
                    continue
                result = await run_once(agents[system], item["request"])
                row = metrics(item, system, k, result)
                record = {"item": item, "row": row, "result": result}
                out.append((row, record))
                if save:
                    save(row, record)
                await asyncio.sleep(
                    pause
                )  # пауза між запусками: ліміти безкоштовного рівня
    return out


def mean(part: list[dict], key: str) -> float:
    return sum(float(r[key]) for r in part) / len(part)


def summarize(rows: list[dict]) -> str:
    lines = [
        "system  n  violations  wrong  ungrounded  seeded_recall  extra  calls  tokens  seconds"
    ]
    for system in ("team", "solo"):
        part = [r for r in rows if r["system"] == system]
        if not part:
            continue
        n = len(part)
        total = sum(int(r["seeded_total"]) for r in part)
        recall = sum(int(r["seeded_found"]) for r in part) / total if total else 0
        lines.append(
            f"{system:<6} {n:>2}  {mean(part, 'violations'):>9.1f}  {mean(part, 'wrong'):>5.1f}  "
            f"{mean(part, 'ungrounded'):>10.1f}  {recall:>13.2f}  {mean(part, 'extra'):>5.1f}  {mean(part, 'llm_calls'):>5.1f}  "
            f"{mean(part, 'tokens'):>6.0f}  {mean(part, 'seconds'):>7.1f}"
        )
    return "\n".join(lines)


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save_row(path: Path, row: dict) -> None:
    new_file = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(row)


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()

    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=1, help="повторів на запит")
    parser.add_argument("--ids", default="", help="наприклад R1,R2")
    parser.add_argument("--systems", default="team,solo")
    parser.add_argument("--pause", type=float, default=20.0)
    parser.add_argument("--out", default=str(HERE / "results.csv"))
    parser.add_argument("--summary", action="store_true", help="лише підсумок з CSV")
    args = parser.parse_args()
    out = Path(args.out)

    if args.summary:
        print(summarize(read_rows(out)))
        return

    from google.adk.models import Gemini
    from google.genai import types

    from app.agent import MODEL, build_workflow
    from app.baseline import build_solo_agent

    model = Gemini(model=MODEL, retry_options=types.HttpRetryOptions(attempts=3))
    items = load_requests([i for i in args.ids.split(",") if i])
    systems = tuple(s for s in args.systems.split(",") if s)
    print(
        f"model: {MODEL}, requests: {len(items)}, runs: {args.runs}, systems: {systems}"
    )
    done = tuple((r["id"], r["system"], int(r["run"])) for r in read_rows(out))
    RAW.mkdir(parents=True, exist_ok=True)

    def save(row: dict, record: dict) -> None:
        name = f"{row['id']}_{row['system']}_{row['run']}.json"
        text = json.dumps(
            {**record, "model": MODEL}, ensure_ascii=False, indent=2, default=str
        )
        (RAW / name).write_text(text, encoding="utf-8")
        save_row(out, row)
        print(row, flush=True)

    asyncio.run(
        experiment(
            build_workflow(model),
            build_solo_agent(model),
            items,
            args.runs,
            args.pause,
            systems,
            done,
            save,
        )
    )
    print(f"\nsaved: {out}, raw: {RAW}\n")
    print(summarize(read_rows(out)))


if __name__ == "__main__":
    main()
