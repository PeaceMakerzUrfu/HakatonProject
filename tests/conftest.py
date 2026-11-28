"""Общие фикстуры тестового набора."""

from __future__ import annotations

import pytest

from drc.dsl import parse_dsl

GOOD_DSL = """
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
"""

DEADLOCK_DSL = """
deal "Условие без выхода"
amount 10000 RUB
party buyer "Иван" as buyer
party seller "Магазин" as seller
initial CREATED
on FUND from buyer: CREATED -> FUNDED
on CONFIRM_DELIVERY from buyer: FUNDED -> LOCKED
terminal SETTLED
"""


@pytest.fixture
def good_contract():
    return parse_dsl(GOOD_DSL)


@pytest.fixture
def deadlock_contract():
    return parse_dsl(DEADLOCK_DSL)
