import json
from copy import deepcopy
from dataclasses import replace

import pytest

from conftest import GOOD_DSL, DEADLOCK_DSL
from drc.agents.critic import Critic, analyze
from drc.models import Contract, Finding, PipelineContext, Severity
from drc.dsl import DSLError, parse_dsl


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
    (GOOD_DSL.replace("timeout 7d", "on CONFIRM_DELIVERY from seller: FUNDED -> DELIVERED\ntimeout 7d"),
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
    dsl = GOOD_DSL.replace("timeout 7d", "on PAY from system: SETTLED -> SETTLED\n"
                           "on PAY from system: UNUSED -> UNUSED\ntimeout 7d")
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


@pytest.mark.parametrize("kind", ["missing_actor", "duplicate_timeout"])
def test_critic_defense_in_depth_for_invalid_ast(kind):
    ast = parse_dsl(GOOD_DSL)
    if kind == "missing_actor":
        ast.transitions = [replace(t, actor=None) if t.event == "PAY" else t
                           for t in ast.transitions]
        invalid = GOOD_DSL.replace("PAY from system:", "PAY:")
    else:
        ast.timeouts.append(replace(ast.timeouts[0], days=8))
        invalid = GOOD_DSL.replace("terminal SETTLED", "timeout 8d from FUNDED -> REFUNDED\nterminal SETTLED")
    # Строгий парсер не пропускает такие DSL; сохраняем проверку самого анализатора.
    with pytest.raises(DSLError):
        parse_dsl(invalid)
    report = analyze(ast)
    assert report.verdict == "reject"
    assert any(a.code == "C_AMBIGUOUS_ACTOR" for a in report.attacks)
    ctx = PipelineContext(raw_text="", contract=Contract("test", invalid))
    critic = Critic()
    critic.run(ctx)
    assert critic.report.verdict == "reject"
    assert any(f.code == "C_INVALID_CONTRACT" for f in ctx.findings)
