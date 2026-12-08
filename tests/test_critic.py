import json
from copy import deepcopy
from pathlib import Path

import pytest

from conftest import GOOD_DSL, DEADLOCK_DSL
from drc.agents.critic import Critic
from drc.models import Contract, Finding, PipelineContext, Severity
from drc.dsl import parse_dsl


def run(dsl):
    ctx = PipelineContext(raw_text="", contract=Contract("test", dsl, parse_dsl(dsl)))
    critic = Critic()
    critic.run(ctx)
    return critic, ctx


def test_clean_report():
    critic, ctx = run(GOOD_DSL)
    assert critic.report.to_dict() == {
        "attacks": [], "suggested_dsl": None, "verdict": "accept"
    }
    assert not ctx.findings


@pytest.mark.parametrize("dsl, code", [
    (GOOD_DSL.replace("DELIVERED -> SETTLED", "DELIVERED -> DELIVERED"),
     "C_DOUBLE_SPEND"),
    (GOOD_DSL.replace("DELIVERED -> SETTLED", "DELIVERED -> DISPUTED"),
     "C_DOUBLE_SPEND"),
    (DEADLOCK_DSL, "C_FUND_LOCK"),
    (DEADLOCK_DSL.replace("terminal SETTLED", "on WAIT from buyer: LOCKED -> FUNDED\nterminal SETTLED"),
     "C_FUND_LOCK"),
    (GOOD_DSL.replace("timeout 3d from DISPUTED -> REFUNDED", ""), "C_FUND_LOCK"),
    (GOOD_DSL.replace("terminal SETTLED", "on CONFIRM_DELIVERY from seller: FUNDED -> DELIVERED\nterminal SETTLED"),
     "C_AMBIGUOUS_ACTOR"),
    (GOOD_DSL.replace("PAY from system:", "PAY:"), "C_AMBIGUOUS_ACTOR"),
    (GOOD_DSL.replace("terminal SETTLED", "timeout 8d from FUNDED -> REFUNDED\nterminal SETTLED"),
     "C_AMBIGUOUS_ACTOR"),
])
def test_attacks(dsl, code):
    critic, ctx = run(dsl)
    report = json.loads(json.dumps(critic.report.to_dict()))
    assert report["verdict"] == "reject"
    assert report["suggested_dsl"] is None
    assert any(a["code"] == code and a["scenario"] and a["fix"]
               for a in report["attacks"])
    assert any(f.code == code and f.source == "critic" and f.severity is Severity.CRITICAL
               and "Правка:" in f.message for f in ctx.findings)


def test_terminal_and_unreachable_edges_ignored():
    dsl = GOOD_DSL.replace("terminal SETTLED", "on PAY from system: SETTLED -> SETTLED\n"
                           "on PAY from system: UNUSED -> UNUSED\nterminal SETTLED")
    critic, _ = run(dsl)
    assert critic.report.verdict == "accept"


def test_preserves_contract_and_other_findings_on_rerun():
    critic, ctx = run(DEADLOCK_DSL)
    original = deepcopy(ctx.contract)
    verifier = Finding("V_TEST", Severity.WARNING, "test", "verifier")
    ctx.findings.append(verifier)
    count = len(ctx.findings)
    critic.run(ctx)
    assert ctx.contract == original
    assert verifier in ctx.findings
    assert len(ctx.findings) == count


@pytest.mark.parametrize("contract", [None, Contract("bad", "invalid")])
def test_invalid_input(contract):
    ctx = PipelineContext(raw_text="", contract=contract)
    critic = Critic()
    critic.run(ctx)
    assert critic.report.verdict == "reject"
    assert ctx.findings[0].code == "C_INVALID_CONTRACT"


def load_cases() -> list[dict]:
    path = Path(__file__).resolve().parents[1] / "data/cases/critic/cases.json"
    return json.loads(path.read_text(encoding="utf-8"))


def critic_case(case: dict):
    marks = ()
    if case["id"] == "CR-43":
        marks = pytest.mark.xfail(
            reason="AST включает состояния из таймаутов до проверки их существования",
            strict=True,
        )
    return pytest.param(case, id=case["id"], marks=marks)


@pytest.mark.parametrize("case", [critic_case(case) for case in load_cases()])
def test_critic_labeled_case(case: dict) -> None:
    ctx = PipelineContext(raw_text=case["raw_text"])
    if case["dsl"] is not None:
        ctx.contract = Contract(case["id"], case["dsl"])
    critic = Critic()
    critic.run(ctx)
    assert critic.report is not None
    report = critic.report.to_dict()
    assert report["verdict"] == case["expected"]["verdict"]
    assert report["suggested_dsl"] is None
    assert {a["code"]: a["priority"] for a in report["attacks"]} == case["expected"]["findings"]
    rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    order = [rank[a["priority"]] for a in report["attacks"]]
    assert order == sorted(order)
    expected_severity = {
        "critical": Severity.CRITICAL,
        "high": Severity.CRITICAL,
        "medium": Severity.WARNING,
        "low": Severity.INFO,
    }
    for attack, finding in zip(report["attacks"], ctx.findings, strict=True):
        assert attack["scenario"].strip() and attack["fix"].strip()
        assert finding.source == "critic" and finding.code == attack["code"]
        assert finding.severity is expected_severity[attack["priority"]]
        assert f"Правка: {attack['fix']}" in finding.message


def test_parse_error_does_not_repeat_untrusted_line() -> None:
    marker = "SYNTHETIC_PRIVATE_LABEL"
    ctx = PipelineContext(raw_text=marker, contract=Contract("test", marker))
    critic = Critic()
    critic.run(ctx)
    assert critic.report is not None
    assert ctx.findings[0].code == "C_INVALID_CONTRACT"
    assert marker not in json.dumps(critic.report.to_dict())
    assert marker not in ctx.findings[0].message


def test_reanalysis_after_manual_dispute_fix() -> None:
    examples = Path(__file__).resolve().parents[1] / "examples"
    original = (examples / "dispute_without_exit.dsl").read_text(encoding="utf-8")
    repaired = (examples / "dispute_with_exit.dsl").read_text(encoding="utf-8")
    ctx = PipelineContext(raw_text="", contract=Contract("test", original))
    critic = Critic()
    critic.run(ctx)
    assert critic.report is not None
    assert critic.report.verdict == "reject"
    assert any("timeout из DISPUTED" in attack.fix for attack in critic.report.attacks)
    ctx.contract = Contract("test", repaired)
    critic.run(ctx)
    assert critic.report.verdict == "accept"
    assert ctx.contract.dsl == repaired
    assert not ctx.findings
