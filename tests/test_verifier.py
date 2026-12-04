from dataclasses import replace

from drc.dsl.ast import Transition
from drc.models import Contract, DealSpec, Severity
from drc.verifier import check_all

from conftest import GOOD_DSL


def _contract(dsl_contract):
    return Contract(case_id="test", dsl="", ast=dsl_contract)


def test_good_contract_has_no_critical_findings(good_contract):
    findings = check_all(_contract(good_contract))
    assert not [f for f in findings if f.severity is Severity.CRITICAL]


def test_deadlock_is_critical(deadlock_contract):
    codes = {f.code for f in check_all(_contract(deadlock_contract))}
    assert "V003_DEADLOCK_STATE" in codes


def test_cycle_with_exit_is_not_deadlock(good_contract):
    contract = replace(
        good_contract,
        transitions=[
            *good_contract.transitions,
            Transition("REOPEN", "DISPUTED", "DELIVERED", "buyer"),
        ],
    )
    assert not [f for f in check_all(_contract(contract)) if f.severity is Severity.CRITICAL]


def test_terminal_state_does_not_make_other_finals_reachable(good_contract):
    contract = replace(
        good_contract,
        transitions=[*good_contract.transitions, Transition("PAY", "SETTLED", "AFTER", "system")],
        terminals=[*good_contract.terminals, "AFTER"],
    )
    findings = check_all(_contract(contract))
    assert any(f.code == "V004_UNREACHABLE_TERMINAL" and "AFTER" in f.message for f in findings)


def test_timeout_must_be_declared_separately(good_contract):
    contract = replace(
        good_contract,
        transitions=[*good_contract.transitions, Transition("TIMEOUT", "FUNDED", "SETTLED")],
    )
    codes = {f.code for f in check_all(_contract(contract))}
    assert "V002_RESERVED_TIMEOUT_EVENT" in codes


def test_amount_mismatch_is_critical(good_contract):
    spec = DealSpec(
        case_id="test",
        raw_text="",
        deal_class="delivery",
        amount=100,
    )
    codes = {f.code for f in check_all(_contract(good_contract), spec)}
    assert "V006_AMOUNT_MISMATCH" in codes


def test_missing_ast_is_rejected():
    findings = check_all(Contract(case_id="test", dsl=GOOD_DSL, ast=None))
    assert findings[0].code == "V000_NO_AST"
    assert findings[0].severity is Severity.CRITICAL
