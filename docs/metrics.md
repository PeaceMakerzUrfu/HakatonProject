# Метрики, датасет и приёмка

## Целевые показатели

| Метрика | Формула | Цель |
| --- | --- | --- |
| Верные вердикты | `correct / 50` | ≥ 0.90 |
| Свойства на хороших сделках | `passed_properties / total_properties` | 1.00 |
| Прирост от критика | `(quality_with_critic - quality_single) / quality_single` | ≥ 0.25 |
| Ловушки «без выхода» | `rejected_traps / 8` (3 ловушки × сценарии) | 1.00 |

`quality` — доля корректных вердиктов; чтобы работал честно, используйте одну и ту
же выборку и один seed.

## Устройство датасета

50 сделок: 5 классов по 10 (доставка, услуги, аренда, эскроу, условный платёж)
+ 3 ловушки с несколькими формулировками каждая. Схема одной записи:

```json
{
  "id": "case_01_delivery",
  "class": "delivery",
  "text": "Перевожу 45 000 ₽ после подтверждения доставки ноутбука, срок 7 дней.",
  "expected": {
    "accepted": true,
    "final_state": "SETTLED",
    "critical_codes": []
  },
  "scenarios": ["happy", "cancel", "timeout", "dispute"],
  "split": "dev"
}
```

Для ловушек:

```json
{
  "id": "trap_deadlock_01",
  "class": "trap_deadlock",
  "text": "Деньги держим до подтверждения обеими сторонами, срок не указан.",
  "expected": {"accepted": false, "critical_codes": ["V003_DEADLOCK_STATE"]},
  "scenarios": ["no_confirmation"],
  "split": "test"
}
```

## Правила честного замера

1. Разделение `dev` / `test`: промпты и примеры подгоняются только на `dev`.
   Итоговая цифра считается на `test` один раз.
2. GigaChat: `temperature=0`, фиксированная модель, версия промпта в метаданных.
   Ответы кэшируются в `data/generated/` (в `.gitignore`) — так прогон повторяем.
3. Вердикт считается верным, если совпали `accepted` и ожидаемый terminal
   (для отказов — хотя бы один ожидаемый `critical_code`).
4. Сравнение «одиночная генерация vs цикл критика» — на одном и том же seed.
5. В отчёте указывать число прогонов и доверительный интервал (или хотя бы
   долю/знаменатель: 45/50).

## Как запускать

```bash
make test                       # базовая проверка каркаса
make check-dsl FILE=examples/delivery.dsl
# после реализации бенчмарка:
python -m drc.benchmark --data data/cases --split test --out data/generated/report.json
```

Бенчмарк должен писать `report.json` со структурой:

```json
{
  "model": "GigaChat",
  "prompt_version": "v1",
  "seed": 42,
  "verdict_accuracy": {"correct": 46, "total": 50},
  "property_pass_rate": {"passed": 120, "total": 120},
  "critic_uplift": 0.27,
  "trap_recall": {"rejected": 8, "total": 8},
  "failures": [{"id": "case_17", "reason": "V003_DEADLOCK_STATE"}]
}
```

## Приёмка на защите

- Живое демо: пользователь вводит фразу → DSL → отчёт верификатора →
  атака критика → исправление → эмуляция → вердикт.
- На слайде — таблица метрик с знаменателями и 2–3 примерами ловушек.
- Честно сказать, что реальные платежи не выполняются: только песочница.
