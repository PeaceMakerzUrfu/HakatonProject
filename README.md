<div align="center">

# 🏦 DRC — AI-контракты для цифрового рубля

**Понимает сделку на русском → собирает контракт → проверяет риски → проигрывает сценарии в песочнице.**

*Прототип хакатона: реальные платежи не выполняются.*

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![GigaChat](https://img.shields.io/badge/GigaChat-API-2E8B57?style=for-the-badge)](https://developers.sber.ru/portal/products/gigachat)
[![pytest](https://img.shields.io/badge/pytest-tests-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![Ruff](https://img.shields.io/badge/Ruff-lint-D7FF64?style=for-the-badge&logo=ruff&logoColor=black)](https://docs.astral.sh/ruff/)
[![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-CI-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/PeaceMakerzUrfu/HakatonProject/actions)

</div>

---

## О проекте

**DRC (Digital Ruble Contracts)** — система, которая помогает безопасно описать сделку с цифровым рублём на обычном языке и заранее проверить, чем она может закончиться.

Пользователь пишет условие вроде:

> «Перевожу 45 000 ₽ продавцу после подтверждения доставки ноутбука.  
> Если доставки нет 7 дней — возврат. Если спор — решает арбитр.»

Система превращает этот текст в формальный контракт, ищет опасные ситуации (деньги зависли, двойная выплата, неверный арбитр, неоднозначные условия) и показывает, как контракт поведёт себя в разных сценариях.

## Что умеет система

- 📝 **Понимать условия сделки** — задаёт уточняющие вопросы и собирает структурированную анкету (`DealSpec`).
- ⚙️ **Генерировать контракт** — переводит анкету в понятный машине DSL-контракт.
- 🔍 **Проверять правила** — находит формальные ошибки и рискованные конструкции (`V001–V006`).
- 🛡️ **Искать атаки** — критик проверяет сценарии двойной траты, зависания средств, неоднозначности ролей и др.
- 🧪 **Эмулировать исполнение** — проигрывает сделку в песочнице: оплата, доставка, спор, таймаут, возврат.
- ✅ **Выдавать вердикт** — контракт принимается только если нет критических замечаний и симуляция прошла успешно (**fail-closed**).

## Как работает пайплайн

```mermaid
flowchart LR
    A[Текст сделки] --> B[1. Интервьюер]
    B -->|DealSpec JSON| C[2. Композер]
    C -->|DSL-контракт| D[3. Верификатор]
    D --> E[4. Критик]
    E --> F[5. Эмулятор]
    F --> G{Вердикт}
    G -->|OK| H[Принять]
    G -->|Есть критические риски| I[Отклонить / исправить]
```

| Этап | Что делает | Результат |
|---|---|---|
| **Интервьюер** | Уточняет сумму, стороны, сроки, условия | `DealSpec` (структурированное описание) |
| **Композер** | Собирает контракт из анкеты | DSL-контракт |
| **Верификатор** | Проверяет формальные свойства | Список замечаний `Finding` |
| **Критик** | Ищет уязвимости и предлагает правки | Отчёт об атаках/рисках |
| **Эмулятор** | Проигрывает сценарии в песочнице | Трасса выполнения + итог |

## 🛠 Стек и инструменты

- **Python 3.11+** — основной язык проекта
- **GigaChat API** — LLM для интервьюера и композера (уточнение условий и генерация DSL из анкеты)
- **Собственный DSL** — текстовый формат контракта + парсер и AST (`src/drc/dsl/`)
- **Верификатор** — формальные проверки правил `V001–V006` (тупики, неоднозначности, сроки, арбитраж, сумма)
- **Критик** — статический анализ графа состояний: зависшие средства, двойная выплата, неверный арбитр, рискованные действия
- **Runtime / эмулятор** — детерминированная машина состояний для проигрывания сценариев в песочнице (без реальных платежей)
- **Веб-интерфейс** — локальный демо-UI на HTML/CSS/JavaScript + встроенный Python HTTP-сервер (`src/drc/ui/`, `start_ui.pyw`)
- **CLI** — команды `drc check`, `drc scenarios`, `drc interview` (Python, `argparse`)
- **pytest** — автотесты пайплайна, DSL, верификатора, эмулятора и агентов
- **Ruff** — линтинг и контроль качества кода
- **GitHub Actions** — CI-проверка `test` на push/PR
- **JSON** — датасеты кейсов и сценариев (`data/`, `examples/`)

## Структура проекта

```text
HakatonProject/
├── src/drc/
│   ├── agents/            # Агенты пайплайна
│   │   ├── interviewer.py # Текст → DealSpec
│   │   ├── composer.py    # DealSpec → DSL
│   │   ├── verifier.py    # Формальные проверки
│   │   ├── critic.py      # Поиск уязвимостей и правки
│   │   └── emulator.py    # Симуляция сценариев
│   ├── dsl/               # Парсер и AST DSL-контрактов
│   ├── verifier/          # Правила V001–V006
│   ├── runtime/           # Машина состояний / эскроу-песочница
│   ├── llm/               # Клиент GigaChat и промпты
│   ├── ui/                # Локальный веб-интерфейс
│   ├── models.py          # Общие модели данных
│   ├── pipeline.py        # Сборка пайплайна и вердикт
│   ├── scenario_report.py # Прогон набора сценариев
│   └── cli.py             # Командный интерфейс
├── tests/                 # Автотесты
├── data/                  # Кейсы и escrow-сценарии
├── examples/              # Примеры DSL-контрактов
├── docs/                  # Архитектура, DSL-спека, метрики, демо
├── scripts/               # Служебные скрипты
├── start_ui.pyw           # Запуск веб-интерфейса
├── Makefile               # Быстрые команды
└── .env.example           # Шаблон настроек GigaChat
```

## Быстрый старт

### 1. Установка

```bash
git clone git@github.com:PeaceMakerzUrfu/HakatonProject.git
cd HakatonProject

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

python -m pip install -e ".[dev]"
```

### 2. Проверка

```bash
python -m pytest -q
python -m drc.cli check examples/delivery.dsl
python -m drc.cli scenarios
```

### 3. Запуск веб-интерфейса

```bash
python3 start_ui.pyw
```

После запуска откроется локальная страница на `127.0.0.1` (только на этом компьютере).

## CLI

```bash
# Проверить DSL-контракт
python -m drc.cli check examples/delivery.dsl

# Прогнать набор сценариев
python -m drc.cli scenarios

# Интерактивное интервью (нужен GigaChat API key)
python -m drc.cli interview
```

## Режим с AI (GigaChat)

Для работы интервьюера и композера нужен ключ GigaChat:

```bash
cp .env.example .env
# Укажите GIGACHAT_API_KEY в .env
```

> Без ключа всё равно работают: проверка DSL, эмуляция, прогон сценариев и веб-демо на готовых примерах.

## Пример DSL

```dsl
# Деньги после получения товара
deal "Доставка ноутбука"
amount 45000 RUB
party buyer "Иван" as buyer
party seller "Магазин" as seller
party arbiter "Арбитраж" as arbiter

initial CREATED
on FUND from buyer: CREATED -> FUNDED
on CONFIRM_DELIVERY from buyer: FUNDED -> DELIVERED
on PAY from system: DELIVERED -> SETTLED
on DISPUTE from buyer: DELIVERED -> DISPUTED
on RESOLVE_PAY from arbiter: DISPUTED -> SETTLED
on RESOLVE_REFUND from arbiter: DISPUTED -> REFUNDED

timeout 7d from FUNDED -> REFUNDED
timeout 3d from DISPUTED -> REFUNDED
terminal SETTLED REFUNDED
```

## Что можно показать на демо

1. **Happy path** — обычная доставка: оплата → подтверждение → выплата.
2. **Спор** — покупатель открывает спор, арбитр принимает решение / срабатывает таймаут.
3. **Ловушка** — контракт со спором без выхода: система находит риск зависших средств и отклоняет его.
4. **Сценарии** — автоматический прогон набора из 50 кейсов.
5. **AI-конструктор** — текст сделки → уточнения → анкета → DSL → проверка (при наличии ключа).

## Ограничения

- Реальные переводы цифрового рубля **не выполняются** — это прототип проверки и эмуляции.
- LLM используется для интервью и генерации DSL; финальное решение принимается детерминированными проверками и симуляцией.
- Проект является техническим прототипом, а не юридической экспертизой.

## Документация

- [Архитектура](docs/architecture.md)
- [Спецификация DSL](docs/dsl-spec.md)
- [Метрики и датасет](docs/metrics.md)
- [Регламент разработки](docs/dev-process.md)
- [Интерфейс демо](docs/interface.md)
- [Сценарий защиты](docs/defense.md)

---

<p align="center">
  Сделано командой хакатона «Цифровой рубль: AI-контракты на естественном языке»
</p>
