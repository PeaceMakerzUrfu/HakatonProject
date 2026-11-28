# Спецификация DSL контракта

Язык небольшой, декларативный, без циклов и внешних вызовов. Размер интерпретатора —
цель 300–500 строк Python. Парсер: `src/drc/dsl/parser.py`, AST: `drc/dsl/ast.py`.

## Синтаксис

```ebnf
contract   := deal_line amount_line party_line+ initial_line transition* timeout* terminal_line ;
deal_line  := "deal" STRING ;
amount_line:= "amount" INT CURRENCY ;
party_line := "party" IDENT STRING "as" IDENT ;
initial_line := "initial" IDENT ;
transition := "on" EVENT ["from" IDENT] ":" IDENT "->" IDENT ;
timeout    := "timeout" INT "d" "from" IDENT "->" IDENT ;
terminal_line := "terminal" IDENT+ ;
```

- Комментарии: `#` до конца строки. `;` в конце строки допускается.
- `IDENT` — `[A-Za-z_][A-Za-z0-9_]*`, состояния — заглавными.
- `CURRENCY` — три заглавные буквы, в кейсе всегда `RUB`.
- Порядок строк: `deal`, `amount`, `party`, `initial`, затем переходы/таймауты,
  затем `terminal`. Парсер требует уникальных имён акторов.

## Пример

```text
deal "Аренда квартиры"
amount 30000 RUB
party tenant "Анна" as buyer
party owner "Сергей" as seller
party arbiter "Арбитраж" as arbiter

initial CREATED
on FUND from buyer: CREATED -> FUNDED
on CONFIRM_DELIVERY from buyer: FUNDED -> DELIVERED
on PAY from system: DELIVERED -> SETTLED
on CANCEL from buyer: FUNDED -> REFUNDED
timeout 10d from FUNDED -> REFUNDED
terminal SETTLED REFUNDED
```

## Семантика

1. Контракт начинается в `initial`. Средства считаются удержанными после
   `FUND` (состояние `FUNDED`).
2. Событие применяется, только если найден переход с совпадающими
   `event`, `source` и `actor`. Иначе исполнение завершается ошибкой
   `E_TRANSITION_NOT_FOUND`.
3. `TIMEOUT` — псевдо-событие: выбирается таймаут по текущему состоянию; если
   таймаутов несколько — контракт неоднозначен (`V002`).
4. Переход в терминальное состояние завершает контракт; дальнейшие события
   отвергаются (`E_ALREADY_TERMINAL`).
5. Нетерминальное состояние без исходящих переходов и таймаутов = тупик
   (`V003_DEADLOCK_STATE`) → вердикт `accepted=false`.
6. Повторное применение одного и того же события к одному состоянию должно быть
   идемпотентным: либо переход недоступен, либо состояние не меняется.

## Ограничения (защита от LLM-ошибок)

- Запрещены произвольный код, сетевые вызовы, чтение файлов, циклы.
- Максимум 32 состояния, 64 перехода, 8 таймаутов, 20 шагов исполнения.
- Все суммы — целые неотрицательные числа; валюта только `RUB`.
- Любой DSL, не разобранный парсером, отвергается целиком (fail-closed).

## Коды ошибок парсера

| Код | Значение |
| --- | --- |
| `E_PARSE_LINE` | неизвестная или некорректная строка (указан номер) |
| `E_DUPLICATE_PARTY` | повторное имя актора |
| `E_DUPLICATE_TRANSITION` | одинаковый (event, source, actor) |
| `E_UNKNOWN_STATE` | переход ссылается на несуществующее состояние |
| `E_MISSING_SECTION` | отсутствует обязательная секция |
| `E_LIMIT_EXCEEDED` | превышен лимит размера контракта |

## Что должен делать композер

Генерировать **только** DSL из раздела «Синтаксис», без обёрток в markdown,
без пояснений. Если условие сделки не укладывается в DSL (например, нужно
внешнее подтверждение банка), вернуть `Finding` `C_UNSUPPORTED_CONDITION`
вместо выдуманного контракта.
