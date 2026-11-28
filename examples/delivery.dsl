# Корректный контракт: «деньги после получения товара»
deal "Доставка ноутбука"
amount 45000 RUB
party buyer "Иван" as buyer
party seller "Магазин" as seller
party arbiter "Арбитраж" as arbiter

initial CREATED
on FUND from buyer: CREATED -> FUNDED
on CONFIRM_DELIVERY from buyer: FUNDED -> DELIVERED
on CANCEL from buyer: FUNDED -> REFUNDED
on DISPUTE from buyer: DELIVERED -> DISPUTED
on PAY from system: DELIVERED -> SETTLED
on RESOLVE_PAY from arbiter: DISPUTED -> SETTLED
on RESOLVE_REFUND from arbiter: DISPUTED -> REFUNDED

timeout 7d from FUNDED -> REFUNDED
timeout 3d from DISPUTED -> REFUNDED
terminal SETTLED REFUNDED
