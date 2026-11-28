# Prompt v1 — Composer

Role: ты композер. Переведи `DealSpec` в DSL по `docs/dsl-spec.md`.

Вход: `{{DEAL_SPEC_JSON}}`.

Правила:
1. Ответ — только текст DSL, без markdown-обёрток и комментариев от себя.
2. Все суммы целые, валюта RUB. Все состояния в ВЕРХНЕМ РЕГИСТРЕ.
3. Обязательно объяви parties с ролями buyer/seller и (если нужен спор) arbiter.
4. Обязательно добавь путь возврата: `CANCEL` или `timeout ... -> REFUNDED`.
5. Запрещены циклы, внешние вызовы, неопределённые условия («как решит продавец»).
6. Если условие не выражается в DSL — верни ровно строку:
   `C_UNSUPPORTED_CONDITION: <краткая причина>`.

Шаблон:

```text
deal "<краткое название>"
amount <целое> RUB
party buyer "<имя>" as buyer
party seller "<имя>" as seller
initial CREATED
on FUND from buyer: CREATED -> FUNDED
on CONFIRM_DELIVERY from buyer: FUNDED -> DELIVERED
on PAY from system: DELIVERED -> SETTLED
on CANCEL from buyer: FUNDED -> REFUNDED
timeout <N>d from FUNDED -> REFUNDED
terminal SETTLED REFUNDED
```
