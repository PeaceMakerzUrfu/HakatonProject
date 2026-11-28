import pytest

from drc.dsl import DSLError, parse_dsl

from conftest import GOOD_DSL


def test_parses_good_contract(good_contract):
    assert good_contract.amount == 45000
    assert good_contract.currency == "RUB"
    assert good_contract.initial == "CREATED"
    assert good_contract.terminals == ["SETTLED", "REFUNDED"]
    assert len(good_contract.transitions) == 7
    assert len(good_contract.timeouts) == 2
    assert "arbiter" in good_contract.actors


def test_ignores_comments_and_empty_lines():
    contract = parse_dsl("# comment\n" + GOOD_DSL.replace("on FUND", "  on FUND") + "\n")
    assert contract.amount == 45000


def test_rejects_unknown_line():
    with pytest.raises(DSLError) as exc:
        parse_dsl(GOOD_DSL + "\nsend money to someone\n")
    assert exc.value.code == "E_PARSE_LINE"
    assert exc.value.line > 0


def test_rejects_duplicate_transition():
    with pytest.raises(DSLError):
        parse_dsl(
            GOOD_DSL.replace(
                "on CONFIRM_DELIVERY from buyer: FUNDED -> DELIVERED",
                "on CONFIRM_DELIVERY from buyer: FUNDED -> DELIVERED\n"
                "on CONFIRM_DELIVERY from buyer: FUNDED -> DELIVERED",
            )
        )
