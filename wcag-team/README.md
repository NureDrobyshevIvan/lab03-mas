# wcag-team

Мультиагентна система «Аудит доступності екрана (WCAG 2.2)» на Google ADK 2.x
(лабораторна робота 3, варіант 10). На вхід приходить HTML-фрагмент екрана і його
текстовий опис, на виході звіт, у якому кожне порушення має номер критерію WCAG 2.2
у форматі X.Y.Z. Паспорт системи лежить у `../MAS-CARD.md`.

## Граф

```
START
  │
intake ──reject──► reject
  │ ok
  ├────────────────┬───────────────────┐        (паралельно, max_concurrency=3)
  ▼                ▼                   ▼
perceivable    operable        understandable
_auditor       _auditor        _auditor
  └────────► audits (JoinNode) ◄───────┘
                   │
            check_findings ──fix──► (усі три аудитори)
                   │ ok
             report_writer
                   │
                 gate ──revise──► (усі три аудитори)   не більше MAX_DRAFTS = 3 раундів
                   │ publish
                publish ──► звіт
```

| Вузол | Тип | Вхід | Вихід (схема) | Ключ стану |
|-------|-----|------|---------------|------------|
| intake | функція | повідомлення користувача | route ok / reject | description, html, drafts, feedback |
| perceivable_auditor | LLM | html, description, feedback | AuditPart | perceivable |
| operable_auditor | LLM | html, description, feedback | AuditPart | operable |
| understandable_auditor | LLM | html, description, feedback | AuditPart | understandable |
| audits | JoinNode | три відповіді аудиторів | словник {вузол: вихід} | - |
| check_findings | функція | словник аудиторів | route ok / fix | findings, raw_findings, findings_json, drafts, feedback, format_issues |
| report_writer | LLM | html, description, findings_json | ReportDraft | report_draft |
| gate | функція | ReportDraft | route publish / revise | feedback, stop_reason |
| publish | функція | стан сесії | Markdown-звіт | report |

Принципи WCAG: perceivable_auditor перевіряє розділ 1, operable_auditor розділ 2,
understandable_auditor розділ 3 і критерії 4.1.2, 4.1.3 (критерію 4.1.1 у WCAG 2.2 немає).

Що перевіряє код, а не модель (`app/nodes.py`):

- запит: є опис (5-500 символів) і HTML (20-6000 символів, є теги), без LLM-викликів у разі відмови;
- кожне порушення: номер у форматі X.Y.Z, критерій є у списку з 86 критеріїв WCAG 2.2 (`app/wcag.py`),
  фрагмент коду, якщо він є, дослівно присутній у вхідному HTML, не більше 6 порушень на аудитора;
- невалідні порушення повертаються авторам разом із зауваженнями; на останньому раунді вони
  відкидаються, тому у звіті немає порушень без правильного номера;
- gate: якщо report_writer не схвалив аудит і раундів уже `MAX_DRAFTS`, граф зупиняється з
  причиною `max_drafts`.

## Формат запиту

```
Опис: форма входу в кабінет студента.
HTML:
<form>...</form>
```

Приклади лежать у `eval/inputs/R1.txt` ... `R5.txt`: R1-R3 з порушеннями, R4-R5 без порушень.
Очікувані критерії для R1-R3 лежать у `eval/expected.json` (список складено при написанні
прикладів, до експерименту).

## Встановлення і запуск

```bash
cp .env.example .env              # вставити GEMINI_API_KEY (файл .env не комітити)
agents-cli install
```

Модель задається змінною `GEMINI_MODEL` (за замовчуванням точна версія `gemini-3.5-flash-lite`).

Тести без API (підмінна модель `tests/scripted.py`) і перевірка коду:

```bash
uv run pytest -q
agents-cli lint
```

У `tests/unit` 20 тестів вузлів, графа й експерименту. У `tests/integration` 4 тести сервера, які
створив Agents CLI: вони надсилають запит без HTML, вузол intake його відхиляє, тому моделі
вони теж не викликають.

Трасування справжніх запусків (потрібен ключ і квота):

```bash
agents-cli playground                                   # http://localhost:8080, вставити вміст eval/inputs/R1.txt
uv run python run_cli.py --file eval/inputs/R1.txt      # звіт і runs/<час>/team_trace.json
uv run python run_cli.py --file eval/inputs/R4.txt
uv run python run_cli.py --file eval/inputs/R1.txt --mode solo   # базова лінія
```

## Експеримент і сліпа оцінка

Один запуск команди це від 4 до 12 викликів моделі, базова лінія це 1 виклик. Кожен запуск одразу
дописується до `eval/results.csv`, повна відповідь лежить у `runs/experiment/`. Якщо експеримент
перервався, та сама команда продовжить його з наступного запуску.

```bash
uv run python -m eval.run_experiment --runs 3                        # усі 5 запитів, обидві системи
uv run python -m eval.run_experiment --runs 3 --ids R1,R2 --systems team
uv run python -m eval.run_experiment --summary                       # середні з eval/results.csv

uv run python -m eval.blind make runs/experiment   # eval/blind_sheet.csv і eval/blind_key.csv
# оцініть звіти 0-2 у колонці score файлу blind_sheet.csv, не відкриваючи blind_key.csv
uv run python -m eval.blind score
```

Метрики в `results.csv`: `violations` (що побачить користувач), `raw_violations` (що сказали
моделі до перевірок в останньому раунді), `wrong` (номер не X.Y.Z або його немає у WCAG 2.2), `ungrounded`
(фрагмент коду не знайдено у вхідному HTML), `seeded_found` / `seeded_total` (скільки з
очікуваних критеріїв знайдено), `extra` (критерії, яких немає у списку очікуваних), `drafts`, `stop_reason`, `llm_calls`, `tokens`, `seconds`.
Для базової лінії перевірки не застосовуються, її відповідь береться як є.

Рубрика сліпої оцінки (0-2) для кожного звіту:

- 0: пропущено більшість очікуваних порушень або є вигадані порушення чи неіснуючі критерії;
- 1: знайдено частину порушень, є окремі неточності у критеріях чи виправленнях;
- 2: знайдено основні порушення, критерії правильні, виправлення конкретні; для екрана без
  порушень звіт не вигадує проблем.

У `blind_sheet.csv` немає ні назви системи, ні рішення, ні кількості раундів, ні розділу
пріоритетів: обидві системи показуються однаковим шаблоном. Для ручної оцінки береться перший
запуск кожного запиту, тобто 10 звітів. П'яти запитів замало, щоб довести перевагу однієї системи.
У підсумках звітів B05 і B07 згадано аудиторів, тому систему в них можна вгадати з тексту.

## Структура

```
wcag-team/
├── app/
│   ├── agent.py       # граф Workflow, App, MODEL
│   ├── agents.py      # чотири LLM-агенти, build_agents(model)
│   ├── schemas.py     # контракти даних (Pydantic)
│   ├── nodes.py       # детерміновані вузли і звіт
│   ├── wcag.py        # список критеріїв WCAG 2.2
│   └── baseline.py    # базова лінія: один агент
├── eval/              # запити, очікування, run_experiment.py, blind.py, results.csv
├── tests/             # scripted.py, fixtures.py, unit/, integration/
├── traces/            # трасування справжніх запусків, описані у звіті
├── run_cli.py         # запуск з термінала, звіт і трасування
└── .env.example  pyproject.toml  uv.lock  agents-cli-manifest.yaml
```
