# Цифровой рубль: AI-контракты на естественном языке

> Умная система перевода денег: понимает условия сделки по-русски, сама пишет
> смарт-контракт для цифрового рубля, проверяет его на ошибки и уязвимости,
> эмулирует исполнение — без участия программиста.

Прототип для хакатона (30.11.2026 — 19.12.2026). **Это каркас репозитория, а не
готовый продукт**: каркас DSL, верификатор и эмулятор уже работают, LLM-агенты
пока имеют чёткие интерфейсы и точки расширения (`NotImplementedError`).

## Пайплайн

```mermaid
flowchart LR
    U[Пользователь: условие сделки текстом] --> I[1 Интервьюер]
    I -->|DealSpec JSON| C[2 Композер]
    C -->|DSL контракт| V[3 Верификатор]
    V -->|свойства| K[4 Критик]
    K -->|уязвимости| E[5 Эмулятор]
    E -->|Verdict| OUT{Принять / Отвергнуть}
    K -.->|до 3 итераций правки| C
```

| Агент | Вход | Выход | Кто реализует |
| --- | --- | --- | --- |
| Интервьюер | свободный текст | `DealSpec` (стороны, сумма, условие, срок) | LLM + валидация полей |
| Композер | `DealSpec` | DSL-контракт | LLM + парсер DSL |
| Верификатор | DSL + `DealSpec` | список `Finding` по формальным свойствам | детерминированный Python |
| Критик | DSL + отчёт верификатора | атаки и уязвимости | LLM + библиотека атак |
| Эмулятор | DSL + сценарии | траектория исполнения, `Verdict` | детерминированная песочница |

## Структура

```text
src/drc/
  agents/        Интервьюер, Композер, Верификатор, Критик, Эмулятор
  dsl/           AST и парсер предметно-ориентированного языка
  verifier/      формальные свойства контракта
  runtime/       машина состояний эскроу, песочница
  llm/           клиент GigaChat и промпты
  models.py      DealSpec, Contract, Finding, SimulationResult, Verdict
  pipeline.py    сборка пайплайна и финальный вердикт
  cli.py         `python -m drc.cli check path/to/contract.dsl`
tests/           pytest-тесты каркаса
data/cases/      5 классов сделок + 3 ловушки (датасет)
docs/            архитектура, DSL, метрики, процесс, настройка GitHub
.github/         CODEOWNERS, шаблоны PR/Issue, CI, правила защиты ветки
scripts/         setup-github.sh — настройка защиты `main`
```

## Быстрый старт

```bash
git clone git@github.com:PeaceMakerzUrfu/HakatonProject.git
cd HakatonProject

python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e '.[dev]'
make test          # или: python -m pytest -q
make check-dsl FILE=examples/delivery.dsl
```

Пример DSL-контракта лежит в `examples/delivery.dsl`.

## Целевые метрики

- ≥ 90% верных вердиктов на 50 сделках.
- 100% тестов свойств на корректных сделках.
- +25% качества после цикла критика относительно одиночной генерации.
- 100% распознанных ловушек «без выхода» (зависшие средства).

Подробности и формулы — в [docs/metrics.md](docs/metrics.md).

## Правила работы с репозиторием

Все участники имеют write-доступ и работают **в своих ветках** `feature/*`,
`fix/*`, `exp/*`, `docs/*`; прямой push в `dev` и `main` запрещён правилами
GitHub. Поток изменений: `feature/* → dev` — PR + зелёный CI `test`;
`dev → main` — PR + зелёный CI + одобрение тимлида (`@PeaceMakerzUrfu/leads`,
CODEOWNERS). Репозиторий: `PeaceMakerzUrfu/HakatonProject`, команды `devs` и
`leads`. Настройка — в [docs/setup-github.md](docs/setup-github.md),
ежедневный процесс — в [docs/dev-process.md](docs/dev-process.md).

## Документы

- [Настройка GitHub, ветки и защита `main`](docs/setup-github.md)
- [Архитектура и контракты агентов](docs/architecture.md)
- [Спецификация DSL](docs/dsl-spec.md)
- [Процесс разработки и роли](docs/dev-process.md)
- [Метрики и датасет](docs/metrics.md)

Источники: [ЦБ РФ, цифровой рубль](https://www.cbr.ru/digital_ruble/),
[GigaChat API](https://developers.sber.ru/docs/ru/gigachat/api).
