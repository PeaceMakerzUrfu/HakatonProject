# Цифровой рубль: AI-контракты на естественном языке

> Умная система перевода денег: понимает условия сделки по-русски, сама пишет
> смарт-контракт для цифрового рубля, проверяет его на ошибки и уязвимости,
> эмулирует исполнение — без участия программиста.

Прототип для хакатона (30.11.2026 — 19.12.2026). **Это макет репозитория, а не
готовый продукт**: DSL, верификатор и эмулятор уже работают, LLM-агенты имеют
готовые интерфейсы и точки расширения (`NotImplementedError`).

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

| Агент | Вход | Выход | Что делать участнику |
| --- | --- | --- | --- |
| Интервьюер | свободный текст | `DealSpec` (стороны, сумма, условие, срок) | реализовать извлечение полей + валидацию |
| Композер | `DealSpec` | DSL-контракт | реализовать генерацию DSL через GigaChat |
| Верификатор | DSL + `DealSpec` | список `Finding` по формальным свойствам | уже работает, расширять правила `V001–V006` |
| Критик | DSL + отчёт верификатора | атаки и уязвимости | реализовать промпт и библиотеку атак |
| Эмулятор | DSL + сценарии | траектория исполнения, `Verdict` | уже работает, добавлять сценарии |

## Что уже есть в макете

- ✅ модель данных: `DealSpec`, `Contract`, `Finding`, `SimulationResult`, `Verdict`;
- ✅ парсер DSL и AST;
- ✅ верификатор `V001–V006`;
- ✅ машина состояний эскроу и песочница;
- ✅ CLI `python -m drc.cli check <файл.dsl>`;
- ✅ интерфейсы пяти агентов и промпты для GigaChat;
- ✅ 19 тестов и CI с обязательным статусом `test`;
- ✅ шаблоны Issue/PR, README для датасета и docs.

Дальше участники подключают GigaChat и доводят агентов до рабочего состояния.

## Структура репозитория

```text
HakatonProject/
├── src/drc/
│   ├── agents/           интерфейсы и реализации агентов
│   │   ├── interviewer.py    Интервьюер (пока NotImplementedError)
│   │   ├── composer.py       Композер (пока NotImplementedError)
│   │   ├── critic.py         Критик (пока NotImplementedError)
│   │   ├── verifier.py       обёртка верификатора
│   │   └── emulator.py       обёртка эмулятора
│   ├── dsl/              AST и парсер DSL
│   │   ├── ast.py
│   │   └── parser.py
│   ├── verifier/         формальные свойства `V001–V006`
│   │   └── properties.py
│   ├── runtime/          машина состояний эскроу
│   │   └── escrow.py
│   ├── llm/              клиент GigaChat и промпты
│   │   ├── gigachat.py
│   │   └── prompts/
│   │       ├── interviewer.md
│   │       ├── composer.md
│   │       └── critic.md
│   ├── models.py         общие модели данных
│   ├── pipeline.py       сборка пайплайна и финальный вердикт
│   └── cli.py            `python -m drc.cli check <файл.dsl>`
├── tests/                pytest-тесты каркаса
├── data/cases/           датасет: 5 классов сделок + 3 ловушки
├── examples/             примеры DSL-контрактов
├── docs/                 архитектура, DSL, метрики, регламент
├── .github/
│   ├── workflows/ci.yml        линтер + тесты, статус `test`
│   ├── ISSUE_TEMPLATE/         шаблоны Issue
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── CODEOWNERS
├── scripts/setup-github.sh     необязательная настройка GitHub
├── pyproject.toml              зависимости и entry points
├── Makefile                    короткие команды `make test`, `make check-dsl`
└── .env.example                шаблон переменных для GigaChat
```

### Куда класть новые вещи

| Что делаете | Куда |
|---|---|
| Логика агента | `src/drc/agents/<agent>.py` |
| Промпт для GigaChat | `src/drc/llm/prompts/<agent>.md` |
| Новое свойство контракта | `src/drc/verifier/properties.py` + тест в `tests/test_verifier.py` |
| Новый сценарий исполнения | `src/drc/runtime/escrow.py` + тест в `tests/test_runtime.py` |
| Кейс сделки или ловушку | `data/cases/` и Issue по шаблону `deal-case.yml` |
| Тест | `tests/test_<тема>.py` |
| Описание решения | `docs/` или README |

## Быстрый старт

```bash
git clone git@github.com:PeaceMakerzUrfu/HakatonProject.git
cd HakatonProject

python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e '.[dev]'
make test                                      # или: python -m pytest -q
make check-dsl FILE=examples/delivery.dsl
```

Пример корректного DSL-контракта: `examples/delivery.dsl`.

Переменные для GigaChat — в `.env.example`; положите свои значения в `.env`
(файл уже в `.gitignore`).

## Как работать в команде

1. Обновитесь от `dev` и создайте свою ветку:

   ```bash
   git switch dev && git pull
   git switch -c feature/<короткое-имя>     # также fix/*, exp/*, docs/*
   ```

2. Сделайте изменение, прогоните проверки:

   ```bash
   make test
   make lint
   ```

3. Отправьте ветку и откройте PR в `dev`:

   ```bash
   git push -u origin HEAD
   gh pr create --base dev --fill
   ```

4. Когда итерация готова, тимлид открывает PR из `dev` в `main`.

Назначение веток:

| Ветка | Для чего |
|---|---|
| `main` | стабильная версия, итог хакатона |
| `dev` | общая интеграционная ветка |
| `feature/*`, `fix/*`, `exp/*`, `docs/*` | личные рабочие зоны участников |

> Важно про GitHub: текущий репозиторий приватный и бесплатный. GitHub не даёт
> на таком тарифе принудительно запретить прямой push в `main`/`dev`. Поэтому
> правила «только через PR и одобрение тимлида» — это **договорённость команды**:
> CI показывает статус `test`, а финальное решение по доступу принимает тимлид.
> Если позже будет подключён платный тариф или репозиторий станет публичным,
> можно включить официальную защиту веток через `scripts/setup-github.sh`.

## Целевые метрики

- ≥ 90% верных вердиктов на 50 сделках.
- 100% тестов свойств на корректных сделках.
- +25% качества после цикла критика относительно одиночной генерации.
- 100% распознанных ловушек «без выхода» (зависшие средства).

Подробности и формулы — в [docs/metrics.md](docs/metrics.md).

## Документы

- [Архитектура и контракты агентов](docs/architecture.md)
- [Спецификация DSL](docs/dsl-spec.md)
- [Метрики и датасет](docs/metrics.md)
- [Регламент работы](docs/dev-process.md)
- [Настройка GitHub (для тимлида)](docs/setup-github.md)

Источники: [ЦБ РФ, цифровой рубль](https://www.cbr.ru/digital_ruble/),
[GigaChat API](https://developers.sber.ru/docs/ru/gigachat/api).
