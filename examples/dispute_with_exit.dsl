# Исправленный пример: согласованный возврат из обоих состояний спора.
deal "Доставка с возвратом при споре"
amount 45000 RUB
party buyer "Иван" as buyer
party seller "Магазин" as seller

initial CREATED
on FUND from buyer: CREATED -> FUNDED
on CONFIRM_DELIVERY from buyer: FUNDED -> DELIVERED
on PAY from system: DELIVERED -> SETTLED
on DISPUTE from buyer: DELIVERED -> DISPUTED
on REVIEW from seller: DISPUTED -> REVIEWING
on REOPEN from buyer: REVIEWING -> DISPUTED

timeout 7d from FUNDED -> REFUNDED
timeout 3d from DISPUTED -> REFUNDED
timeout 3d from REVIEWING -> REFUNDED
terminal SETTLED REFUNDED
