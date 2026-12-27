"""Готові відповіді агентів для тестів."""

HTML = (
    '<form><input type="text" placeholder="Email"><input type="password">'
    '<div class="btn" onclick="send()">Увійти</div></form>'
)
REQUEST = f"Опис: форма входу в кабінет студента.\nHTML:\n{HTML}"

P = "ROLE: perceivable_auditor"
O = "ROLE: operable_auditor"  # noqa: E741
U = "ROLE: understandable_auditor"
W = "ROLE: report_writer"
SOLO = "ROLE: single_auditor"


def finding(criterion, evidence, severity="medium"):
    return {
        "criterion": criterion,
        "evidence": evidence,
        "severity": severity,
        "problem": "проблема",
        "fix": "виправлення",
    }


F_INPUT = finding("1.3.1", '<input type="text" placeholder="Email">')
F_KEY = finding("2.1.1", '<div class="btn" onclick="send()">', "high")
F_LABEL = finding("3.3.2", '<input type="password">')
F_ROLE = finding("4.1.2", '<div class="btn" onclick="send()">Увійти</div>')

PERCEIVABLE = {"findings": [F_INPUT]}
OPERABLE = {"findings": [F_KEY]}
UNDERSTANDABLE = {"findings": [F_LABEL, F_ROLE]}

APPROVE = {
    "summary": "Форма майже недоступна з клавіатури.",
    "priorities": [{"criterion": "2.1.1", "reason": "кнопка недоступна з клавіатури"}],
    "decision": "APPROVE",
    "comments": [],
}
REVISE = {**APPROVE, "decision": "REVISE", "comments": ["operable: перевірте фокус"]}


def team_script(**over):
    base = {P: [PERCEIVABLE], O: [OPERABLE], U: [UNDERSTANDABLE], W: [APPROVE]}
    return {**base, **over}
