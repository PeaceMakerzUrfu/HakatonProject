from dataclasses import replace

import pytest

from drc.dsl import parse_dsl
from drc.dsl.ast import Timeout, Transition
from drc.runtime import EscrowMachine, TransitionError, find_path, simulate
from drc.runtime.escrow import MAX_STEPS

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


def test_actor_cannot_trigger_timeout(good_contract):
    result = simulate(good_contract, [("FUND", "buyer"), ("TIMEOUT", "buyer")])
    assert not result.ok
    assert result.final_state == "FUNDED"
    assert len(result.trace) == 1


def test_ambiguous_timeouts_cannot_run(good_contract):
    contract = replace(
        good_contract, timeouts=[*good_contract.timeouts, Timeout(1, "FUNDED", "SETTLED")]
    )
    result = simulate(contract, [("FUND", "buyer"), ("TIMEOUT", None)])
    assert not result.ok
    assert result.final_state == "FUNDED"
    assert "неоднозначный" in result.error


@pytest.mark.parametrize("steps", [MAX_STEPS, MAX_STEPS + 1])
def test_step_limit(good_contract, steps):
    terminal = f"S{steps}"
    contract = replace(
        good_contract,
        initial="S0",
        transitions=[Transition("GO", f"S{i}", f"S{i + 1}", "system") for i in range(steps)],
        timeouts=[],
        terminals=[terminal],
    )
    events = [("GO", "system")] * steps
    result = simulate(contract, events)
    assert len(result.trace) == MAX_STEPS
    if steps == MAX_STEPS:
        assert result.ok
        assert result.final_state == terminal
        assert find_path(contract, terminal) == events
    else:
        assert not result.ok
        assert "превышен лимит" in result.error
        assert find_path(contract, terminal) is None


def test_terminal_state_cannot_be_left(good_contract):
    contract = replace(
        good_contract,
        transitions=[*good_contract.transitions, Transition("PAY", "SETTLED", "AFTER", "system")],
        terminals=[*good_contract.terminals, "AFTER"],
    )
    path = find_path(contract, "SETTLED")
    assert path is not None
    result = simulate(contract, [*path, ("PAY", "system")])
    assert not result.ok
    assert result.final_state == "SETTLED"
    assert len(result.trace) == len(path)
    assert find_path(contract, "AFTER") is None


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
