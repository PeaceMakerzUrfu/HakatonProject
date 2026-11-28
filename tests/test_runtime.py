import pytest

from drc.dsl import parse_dsl
from drc.runtime import EscrowMachine, TransitionError, find_path, simulate

from conftest import GOOD_DSL


def test_happy_path_settles(good_contract):
    machine = EscrowMachine(good_contract)
    for event, actor in find_path(good_contract, "SETTLED"):
        machine.step(event, actor)
    assert machine.is_terminal
    assert machine.state == "SETTLED"
    assert machine.trace[0].startswith("CREATED --FUND(buyer)-->")


def test_timeout_refunds(good_contract):
    result = simulate(good_contract, [("FUND", "buyer"), ("TIMEOUT", None)])
    assert result.ok
    assert result.final_state == "REFUNDED"
    assert "TIMEOUT(7d)" in result.trace[-1]


def test_dispute_is_resolvable(good_contract):
    result = simulate(
        good_contract,
        [
            ("FUND", "buyer"),
            ("CONFIRM_DELIVERY", "buyer"),
            ("DISPUTE", "buyer"),
            ("TIMEOUT", None),
        ],
    )
    assert result.ok
    assert result.final_state == "REFUNDED"


def test_invalid_transition_is_blocked(good_contract):
    result = simulate(good_contract, [("PAY", "system")])
    assert not result.ok
    assert result.error is not None


def test_deadlock_state_detected(deadlock_contract):
    machine = EscrowMachine(deadlock_contract)
    machine.step("FUND", "buyer")
    machine.step("CONFIRM_DELIVERY", "buyer")
    assert machine.state == "LOCKED"
    assert machine.is_deadlocked()
    with pytest.raises(TransitionError):
        machine.step("PAY", "system")


def test_each_terminal_reachable(good_contract):
    for terminal in good_contract.terminals:
        assert find_path(good_contract, terminal) is not None


def test_parse_helper_available():
    assert parse_dsl(GOOD_DSL).terminals == ["SETTLED", "REFUNDED"]
