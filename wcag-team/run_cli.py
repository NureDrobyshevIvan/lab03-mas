"""Запуск системи з термінала зі збереженням звіту і трасування.

uv run python run_cli.py "Опис: ...\nHTML:\n<...>" [--mode team|solo]
uv run python run_cli.py --file eval/inputs/R1.txt
"""

import argparse
import asyncio
import json
import time
from collections import defaultdict
from pathlib import Path

from google.adk import Workflow
from google.adk.runners import InMemoryRunner
from google.genai import types

APP_NAME = "wcag_team"


async def run_once(agent, request: str) -> dict:
    """Виконує агента або граф один раз і повертає стан, трасування і метрики."""
    runner = InMemoryRunner(agent=agent, app_name=APP_NAME)
    session = await runner.session_service.create_session(
        app_name=APP_NAME, user_id="student"
    )
    trace, calls, tokens = [], defaultdict(int), defaultdict(int)
    started = time.perf_counter()
    message = types.Content(role="user", parts=[types.Part(text=request)])
    async for event in runner.run_async(
        user_id="student", session_id=session.id, new_message=message
    ):
        text = ""
        if event.content and event.content.parts:
            text = "".join(p.text or "" for p in event.content.parts)
        route = event.actions.route if event.actions else None
        # події вузлів-функцій мають автором сам граф, їх не рахуємо як виклики LLM
        from_model = (
            text
            and event.author != "user"
            and not (isinstance(agent, Workflow) and event.author == agent.name)
        )
        if event.usage_metadata or from_model:
            calls[event.author] += 1
        if event.usage_metadata:
            tokens[event.author] += event.usage_metadata.total_token_count or 0
        node = (event.node_info.path or "") if event.node_info else ""
        trace.append(
            {
                "t": round(time.perf_counter() - started, 2),
                "author": event.author,
                "node": node.split("/")[-1],
                "route": route,
                "text": text[:3000],
                "output": str(event.output)[:300] if event.output else "",
            }
        )
    session = await runner.session_service.get_session(
        app_name=APP_NAME, user_id="student", session_id=session.id
    )
    return {
        "state": dict(session.state) if session else {},
        "trace": trace,
        "llm_calls": dict(calls),
        "tokens": dict(tokens),
        "seconds": round(time.perf_counter() - started, 2),
    }


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()  # GEMINI_API_KEY і GEMINI_MODEL з .env

    from google.adk.models import Gemini

    from app.agent import MODEL, build_workflow
    from app.baseline import build_solo_agent, solo_findings
    from app.nodes import render_findings

    parser = argparse.ArgumentParser()
    parser.add_argument("request", nargs="?", default="")
    parser.add_argument("--file", help="файл із запитом (опис і HTML)")
    parser.add_argument("--mode", choices=["team", "solo"], default="team")
    args = parser.parse_args()
    request = Path(args.file).read_text(encoding="utf-8") if args.file else args.request
    if not request.strip():
        parser.error("потрібен запит або --file")

    model = Gemini(model=MODEL, retry_options=types.HttpRetryOptions(attempts=3))
    agent = build_workflow(model) if args.mode == "team" else build_solo_agent(model)
    result = asyncio.run(run_once(agent, request))

    state = result["state"]
    if args.mode == "solo":
        solo = state.get("solo") or {}
        report = render_findings(
            solo_findings(solo), solo.get("summary", ""), solo.get("priorities")
        )
    else:
        report = state.get("report") or "Звіт не сформовано."
    print(report)
    print(
        f"\n[{args.mode}] model: {MODEL}, LLM calls: {result['llm_calls']}, "
        f"tokens: {sum(result['tokens'].values())}, time: {result['seconds']} s"
    )

    out = Path("runs") / time.strftime("%Y%m%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{args.mode}_report.md").write_text(report, encoding="utf-8")
    (out / f"{args.mode}_trace.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
