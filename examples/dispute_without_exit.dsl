# Оплата и возврат доступны, но из спора нет пути к финалу.
deal "Доставка со спором без выхода"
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
terminal SETTLED REFUNDED
