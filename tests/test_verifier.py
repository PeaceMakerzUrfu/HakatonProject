from dataclasses import replace

import pytest

from drc.agents.emulator import Emulator
from drc.agents.verifier import Verifier
from drc.dsl import parse_dsl
from drc.dsl.ast import PartyDecl, Timeout, Transition
from drc.models import Contract, DealClass, DealSpec, Party, PipelineContext, Severity
from drc.pipeline import build_verdict
from drc.verifier import check_all

from conftest import GOOD_DSL


def _contract(dsl_contract):
    return Contract(case_id="test", dsl="", ast=dsl_contract)


@pytest.fixture
def delivery_spec():
    return DealSpec(
        case_id="test",
        raw_text="",
        deal_class=DealClass.DELIVERY,
        parties=[Party("Иван", "buyer"), Party("Магазин", "seller")],
        amount=45000,
        deadline_days=7,
    )


def test_good_contract_has_no_critical_findings(good_contract):
    findings = check_all(_contract(good_contract))
    assert not [f for f in findings if f.severity is Severity.CRITICAL]


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("amount", 0, "V001_NO_AMOUNT"),
        ("parties", [], "V001_NO_PARTIES"),
        ("initial", "", "V001_NO_INITIAL"),
        ("terminals", [], "V001_NO_TERMINAL"),
        ("transitions", [], "V001_NO_TRANSITIONS"),
    ],
)
def test_v001_requires_complete_ast(good_contract, field, value, code):
    contract = replace(good_contract, **{field: value})
    codes = {f.code for f in check_all(_contract(contract)) if f.severity is Severity.CRITICAL}
    assert code in codes


def test_v002_rejects_conflicting_transitions_and_timeouts(good_contract):
    contract = replace(
        good_contract,
        transitions=[*good_contract.transitions, Transition("FUND", "CREATED", "SETTLED", "buyer")],
        timeouts=[*good_contract.timeouts, Timeout(5, "FUNDED", "SETTLED")],
    )
    codes = {f.code for f in check_all(_contract(contract)) if f.severity is Severity.CRITICAL}
    assert {"V002_DUPLICATE_TRANSITION", "V002_MULTIPLE_TIMEOUTS"} <= codes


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


def test_v002_requires_positive_timeout_and_arbiter(good_contract):
    contract = replace(
        parse_dsl(GOOD_DSL.replace("RESOLVE_PAY from arbiter", "RESOLVE_PAY from seller")),
        timeouts=[Timeout(0, "FUNDED", "REFUNDED"), *good_contract.timeouts[1:]],
    )
    codes = {f.code for f in check_all(_contract(contract)) if f.severity is Severity.CRITICAL}
    assert {"V002_INVALID_TIMEOUT", "V002_ARBITER_REQUIRED"} <= codes


@pytest.mark.parametrize("timeout", ["", "timeout 3d from UNDER_REVIEW -> UNDER_REVIEW"])
def test_dispute_cannot_depend_on_arbiter_forever(timeout):
    dsl = GOOD_DSL.replace("timeout 3d from DISPUTED -> REFUNDED", timeout)
    contract = parse_dsl(dsl.replace("DISPUTED", "UNDER_REVIEW"))
    codes = {f.code for f in check_all(_contract(contract)) if f.severity is Severity.CRITICAL}
    assert "V003_DISPUTE_NO_TIMEOUT_EXIT" in codes
    assert "V003_DEADLOCK_STATE" not in codes


@pytest.mark.parametrize(
    ("terminals", "severity"),
    [(["SETTLED"], Severity.WARNING), (["SETTLED", "REFUNDED"], Severity.CRITICAL)],
)
def test_v005_distinguishes_absent_and_unreachable_refund(good_contract, terminals, severity):
    contract = replace(
        good_contract,
        terminals=terminals,
        transitions=[t for t in good_contract.transitions if t.target != "REFUNDED"],
        timeouts=[],
    )
    refund_findings = [f for f in check_all(_contract(contract)) if f.code == "V005_NO_REFUND_PATH"]
    assert len(refund_findings) == 1
    assert refund_findings[0].severity == severity


def test_v006_accepts_matching_spec_with_a_separate_dispute_timeout(good_contract, delivery_spec):
    assert check_all(_contract(good_contract), delivery_spec) == []


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"amount": 100}, "V006_AMOUNT_MISMATCH"),
        ({"currency": "USD"}, "V006_CURRENCY_MISMATCH"),
        ({"parties": [Party("Пётр", "buyer"), Party("Магазин", "seller")]}, "V006_PARTY_MISMATCH"),
        ({"parties": [Party("Иван", "seller"), Party("Магазин", "buyer")]}, "V006_PARTY_MISMATCH"),
        ({"deadline_days": 3}, "V006_DEADLINE_MISMATCH"),
    ],
)
def test_v006_rejects_disagreement_with_spec(good_contract, delivery_spec, changes, code):
    spec = replace(delivery_spec, **changes)
    codes = {
        f.code for f in check_all(_contract(good_contract), spec) if f.severity is Severity.CRITICAL
    }
    assert code in codes


def test_v006_accepts_role_aliases_and_legacy_party_names(good_contract, delivery_spec):
    spec = replace(delivery_spec, parties=[Party(" иван ", "tenant"), Party("seller", "seller")])
    assert check_all(_contract(good_contract), spec) == []


def test_v006_rejects_added_recipient(good_contract, delivery_spec):
    contract = replace(
        good_contract, parties=[*good_contract.parties, PartyDecl("other", "Другой", "seller")]
    )
    codes = {f.code for f in check_all(_contract(contract), delivery_spec)}
    assert "V006_PARTY_MISMATCH" in codes


def test_v006_distinguishes_party_label_from_dsl_identifier(delivery_spec):
    contract = parse_dsl(
        GOOD_DSL.replace("party buyer", "party Alice").replace("from buyer:", "from Alice:")
    )
    spec = replace(delivery_spec, parties=[Party("Alice", "buyer"), Party("Магазин", "seller")])
    codes = {f.code for f in check_all(_contract(contract), spec)}
    assert "V006_PARTY_MISMATCH" in codes


def test_v006_requires_deadline_after_fund(good_contract, delivery_spec):
    contract = replace(
        good_contract,
        timeouts=[Timeout(7, "DISPUTED", "REFUNDED"), Timeout(7, "STANDBY", "REFUNDED")],
    )
    codes = {f.code for f in check_all(_contract(contract), delivery_spec)}
    assert "V006_DEADLINE_MISSING" in codes


def test_v006_uses_the_only_reachable_timeout_without_fund(good_contract, delivery_spec):
    fund, *transitions = good_contract.transitions
    contract = replace(
        good_contract,
        transitions=[
            replace(fund, event="HOLD"),
            *(t for t in transitions if "DISPUTED" not in (t.source, t.target)),
        ],
        timeouts=[Timeout(7, "FUNDED", "REFUNDED"), Timeout(1, "STANDBY", "REFUNDED")],
    )
    assert check_all(_contract(contract), delivery_spec) == []


def test_v006_reports_ambiguous_deadline_without_fund(good_contract, delivery_spec):
    fund, *transitions = good_contract.transitions
    contract = replace(good_contract, transitions=[replace(fund, event="HOLD"), *transitions])
    codes = {f.code for f in check_all(_contract(contract), delivery_spec)}
    assert "V006_DEADLINE_AMBIGUOUS" in codes


def test_deadline_mismatch_blocks_verdict_even_if_emulation_passes(good_contract, delivery_spec):
    ctx = PipelineContext(
        raw_text="",
        contract=_contract(good_contract),
        spec=replace(delivery_spec, deadline_days=10),
    )
    Verifier().run(ctx)
    Emulator().run(ctx)
    verdict = build_verdict(ctx)
    assert verdict.simulation is not None and verdict.simulation.ok
    assert not verdict.accepted
    assert [f.code for f in verdict.blocking_findings] == ["V006_DEADLINE_MISMATCH"]


def test_missing_ast_is_rejected():
    findings = check_all(Contract(case_id="test", dsl=GOOD_DSL, ast=None))
    assert findings[0].code == "V000_NO_AST"
    assert findings[0].severity is Severity.CRITICAL
