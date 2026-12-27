"""Детерміновані вузли графа: перевірки і маршрутизація без LLM."""

import json
import re

from google.adk import Context, Event

from .wcag import CRITERIA

MAX_DRAFTS = 3  # скільки раундів аудиту дозволено
MAX_FINDINGS = 6  # порушень від одного аудитора
MIN_HTML = 20
MAX_HTML = 6000
MIN_DESC = 5
MAX_DESC = 500

CRITERION = re.compile(r"^\d\.\d{1,2}\.\d{1,2}$")
TAG = re.compile(r"<[a-zA-Z][^>]*>")
HTML_MARK = re.compile(r"^\s*HTML\s*:", re.IGNORECASE | re.MULTILINE)
DESC_MARK = re.compile(r"^\s*(Опис|Description)\s*:", re.IGNORECASE)

# ім'я вузла -> принцип
AUDITORS = {
    "perceivable_auditor": "perceivable",
    "operable_auditor": "operable",
    "understandable_auditor": "understandable",
}


def as_text(node_input) -> str:
    # перше повідомлення графа приходить як types.Content, а не рядок
    if hasattr(node_input, "parts"):
        return "".join(p.text or "" for p in node_input.parts or [])
    return str(node_input or "")


def parse_request(text: str) -> tuple[str, str]:
    """Ділить запит на опис і HTML за позначкою HTML:"""
    m = HTML_MARK.search(text)
    if not m:
        return text.strip(), ""
    desc = DESC_MARK.sub("", text[: m.start()].strip(), count=1)
    return desc.strip(), text[m.end() :].strip()


def request_issue(desc: str, html: str) -> str | None:
    if not html:
        return "Додайте HTML-фрагмент після рядка «HTML:»."
    if len(html) < MIN_HTML or not TAG.search(html):
        return "HTML-фрагмент замалий або не містить тегів."
    if len(html) > MAX_HTML:
        return f"HTML довший за {MAX_HTML} символів; скоротіть його."
    if len(desc) < MIN_DESC:
        return "Додайте текстовий опис екрана перед рядком «HTML:»."
    if len(desc) > MAX_DESC:
        return f"Опис довший за {MAX_DESC} символів; скоротіть його."
    return None


def intake(ctx: Context, node_input) -> Event:
    desc, html = parse_request(as_text(node_input))
    ctx.state["drafts"] = 0
    ctx.state["feedback"] = ""
    ctx.state["format_issues"] = []
    issue = request_issue(desc, html)
    if issue:
        return Event(route="reject", output=issue)
    ctx.state["description"] = desc
    ctx.state["html"] = html
    return Event(route="ok", output=f"Опис: {desc}\nHTML: {html}")


def norm(s: str) -> str:
    return " ".join(s.split()).lower()


def finding_issue(f: dict, html: str) -> str | None:
    """Чому порушення не проходить перевірку, або None."""
    c = str(f.get("criterion", "")).strip()
    if not CRITERION.match(c):
        return f"критерій «{c}» не у форматі X.Y.Z"
    if c not in CRITERIA:
        return f"критерію {c} немає у WCAG 2.2"
    ev = norm(str(f.get("evidence", "")))
    if ev and ev not in norm(html):
        return f"фрагмент для {c} не знайдено в HTML"
    return None


def check_findings(ctx: Context, node_input) -> Event:
    """Після аудиторів: лишає лише правильні порушення, невалідні повертає авторам."""
    drafts = ctx.state.get("drafts", 0) + 1
    ctx.state["drafts"] = drafts
    html = ctx.state.get("html", "")
    good, raw, issues, seen = [], [], [], set()
    for name, who in AUDITORS.items():
        part = (node_input or {}).get(name) or {}
        items = part.get("findings") or []
        if len(items) > MAX_FINDINGS:
            issues.append(
                f"{who}: потрібно не більше {MAX_FINDINGS} порушень, "
                f"отримано {len(items)}."
            )
            items = items[:MAX_FINDINGS]
        for i, f in enumerate(items, 1):
            raw.append({**f, "by": who})
            why = finding_issue(f, html)
            if why:
                issues.append(f"{who}: порушення {i}, {why}.")
                continue
            c = f["criterion"].strip()
            key = (c, norm(f.get("evidence", "")))
            if key not in seen:
                seen.add(key)
                good.append({**f, "criterion": c, "by": who})
    ctx.state["raw_findings"] = raw
    ctx.state["findings"] = good
    ctx.state["findings_json"] = json.dumps(good, ensure_ascii=False)
    if issues and drafts < MAX_DRAFTS:
        ctx.state["feedback"] = "\n".join(issues)
        return Event(route="fix", output=issues)
    ctx.state["format_issues"] = issues  # на останній спробі лише фіксуємо
    return Event(route="ok", output=good)


def gate(ctx: Context, node_input) -> Event:
    """Рішення report_writer і ліміт раундів: куди йти далі."""
    draft = node_input or {}
    if draft.get("decision") == "APPROVE":
        ctx.state["stop_reason"] = "approved"
        return Event(route="publish", output=draft)
    if ctx.state.get("drafts", 0) >= MAX_DRAFTS:
        ctx.state["stop_reason"] = "max_drafts"
        return Event(route="publish", output=draft)
    ctx.state["feedback"] = "\n".join(draft.get("comments", []))
    return Event(route="revise", output=draft)


def sort_key(criterion: str) -> list[int]:
    parts = str(criterion).split(".")
    return [int(p) if p.isdigit() else 99 for p in parts]


def render_findings(
    findings: list[dict], summary: str = "", priorities: list[dict] | None = None
) -> str:
    """Текст звіту без службових позначок системи (його ж використовує сліпа оцінка)."""
    found = {f["criterion"] for f in findings}
    lines = ["# Аудит доступності екрана (WCAG 2.2)", "", summary or "", ""]
    lines.append(f"## Порушення ({len(findings)})")
    for f in sorted(findings, key=lambda x: sort_key(x["criterion"])):
        name, level = CRITERIA.get(f["criterion"], ("немає у WCAG 2.2", "?"))
        lines += [
            f"- {f['criterion']} {name} (рівень {level}), серйозність: {f['severity']}",
            f"  Проблема: {f['problem']}",
            f"  Фрагмент: {f.get('evidence') or 'елемент відсутній'}",
            f"  Виправлення: {f['fix']}",
        ]
    top = [p for p in priorities or [] if p.get("criterion") in found]
    if top:
        lines += ["", "## Пріоритети"]
        lines += [f"{i}. {p['criterion']}: {p['reason']}" for i, p in enumerate(top, 1)]
    return "\n".join(lines)


def render_report(state: dict) -> str:
    """Підсумковий звіт зі стану сесії; вузол publish викликає саме його."""
    draft = state.get("report_draft") or {}
    text = render_findings(
        state.get("findings") or [], draft.get("summary", ""), draft.get("priorities")
    )
    lines = [
        text,
        "",
        "## Рішення",
        f"{draft.get('decision', '?')}, раундів аудиту: {state.get('drafts', 0)} "
        f"(причина зупинки: {state.get('stop_reason', '?')}).",
    ]
    if draft.get("decision") != "APPROVE" and draft.get("comments"):
        lines += ["", "Невиконані зауваження:", *[f"- {c}" for c in draft["comments"]]]
    if state.get("format_issues"):
        lines += [
            "",
            "Відхилені порушення:",
            *[f"- {i}" for i in state["format_issues"]],
        ]
    return "\n".join(lines)


def publish(ctx: Context, node_input) -> Event:
    report = render_report(ctx.state.to_dict())
    ctx.state["report"] = report
    return Event(message=report, output=report)


def reject(ctx: Context, node_input) -> Event:
    return Event(message=f"Запит відхилено: {node_input}", output=None)
