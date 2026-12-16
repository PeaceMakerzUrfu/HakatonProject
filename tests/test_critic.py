import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

from conftest import GOOD_DSL, DEADLOCK_DSL
from drc.agents.critic import Critic, analyze
from drc.models import Contract, Finding, PipelineContext, Severity
from drc.dsl import DSLError, parse_dsl
from drc.dsl.ast import PartyDecl, Timeout, Transition
from drc.runtime import find_path, simulate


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


ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "data/cases/critic/cases.json").read_text(encoding="utf-8"))

# В старой грамматике разрешалось добавлять переходы и таймауты после terminal.
LEGACY_ORDER = {
    "CR-06", "CR-09", "CR-10", "CR-19", "CR-20", "CR-21", "CR-22", "CR-26",
    "CR-30", "CR-35", "CR-36", "CR-45", "CR-46", "CR-47", "CR-56",
}
# Эти строки теперь запрещены даже при правильном порядке секций.
# Проверяем отказ Critic.run и отдельно исходную разметку на уровне analyze.
ZERO_TIMEOUT = ("timeout 0d from FUNDED -> REFUNDED", Timeout(0, "FUNDED", "REFUNDED"))
LEGACY_NODES = {
    "CR-07": ("on PAY: DELIVERED -> SETTLED", Transition("PAY", "DELIVERED", "SETTLED")),
    "CR-08": ("timeout 8d from FUNDED -> REFUNDED", Timeout(8, "FUNDED", "REFUNDED")),
    "CR-18": ('party system "Арбитраж" as arbiter', PartyDecl("system", "Арбитраж", "arbiter")),
    "CR-23": (
        "on TIMEOUT from system: DISPUTED -> REFUNDED",
        Transition("TIMEOUT", "DISPUTED", "REFUNDED", "system"),
    ),
    "CR-24": ("on TIMEOUT: DISPUTED -> REFUNDED", Transition("TIMEOUT", "DISPUTED", "REFUNDED")),
    "CR-28": ZERO_TIMEOUT,
    "CR-29": ("timeout 4d from DISPUTED -> REFUNDED", Timeout(4, "DISPUTED", "REFUNDED")),
    "CR-53": ZERO_TIMEOUT,
}


def test_critic_dataset_ids():
    ids = [case["id"] for case in CASES]
    assert len(ids) == len(set(ids))
    assert {f"CR-{i:02}" for i in range(1, 57)} <= set(ids)


def ordered_dsl(dsl):
    # Стабильная сортировка сохраняет порядок переходов внутри секции.
    order = {"on": 1, "timeout": 2, "terminal": 3}
    lines = sorted(dsl.splitlines(), key=lambda line: order.get(line.partition(" ")[0], 0))
    return "\n".join(lines)


def legacy_ast(case):
    line, node = LEGACY_NODES[case["id"]]
    lines = case["dsl"].splitlines()
    lines.remove(line)
    ast = parse_dsl("\n".join(lines))
    if isinstance(node, Transition):
        ast.transitions.append(node)
    elif isinstance(node, Timeout):
        ast.timeouts.append(node)
    else:
        ast.parties.append(node)
    return ast


def run_case(case, dsl):
    ctx = PipelineContext(raw_text=case["raw_text"], case_id=case["id"])
    if dsl is not None:
        ctx.contract = Contract(case["id"], dsl)
    critic = Critic()
    critic.run(ctx)
    assert critic.report is not None
    for attack, finding in zip(critic.report.attacks, ctx.findings, strict=True):
        assert finding.source == "critic" and finding.code == attack.code
        assert finding.severity is Severity(attack.severity)
        assert f"Правка: {attack.fix}" in finding.message
    return critic.report


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_critic_labeled_case(case):
    report = run_case(case, case["dsl"])
    if case["id"] in LEGACY_ORDER or case["id"] in LEGACY_NODES:
        assert report.verdict == "reject"
        assert [(a.code, a.priority) for a in report.attacks] == [
            ("C_INVALID_CONTRACT", "critical")
        ]
        if case["id"] in LEGACY_ORDER:
            report = run_case(case, ordered_dsl(case["dsl"]))
        else:
            report = analyze(legacy_ast(case))

    result = report.to_dict()
    assert result["verdict"] == case["expected"]["verdict"]
    assert result["suggested_dsl"] is None
    attacks = result["attacks"]
    assert {a["code"]: a["priority"] for a in attacks} == case["expected"]["findings"]
    priorities = ["critical", "high", "medium", "low"]
    ranks = [priorities.index(a["priority"]) for a in attacks]
    assert ranks == sorted(ranks)
    for attack in attacks:
        assert attack["scenario"].strip() and attack["fix"].strip()
        assert attack["severity"] == {
            "critical": "critical", "high": "critical", "medium": "warning", "low": "info",
        }[attack["priority"]]


def test_critic_dispute_fix():
    examples = ROOT / "examples"
    original = (examples / "dispute_without_exit.dsl").read_text(encoding="utf-8")
    repaired = (examples / "dispute_with_exit.dsl").read_text(encoding="utf-8")
    critic, ctx = run(original)
    assert critic.report.verdict == "reject"
    assert critic.report.suggested_dsl is None
    assert ctx.contract.dsl == original
    assert [a.code for a in critic.report.attacks] == ["C_FUND_LOCK", "C_FUND_LOCK"]
    original_ast = ctx.contract.ast
    states = ("DISPUTED", "REVIEWING")
    for state, attack in zip(states, critic.report.attacks, strict=True):
        assert state in attack.scenario and f"timeout из {state}" in attack.fix
        print(f"{attack.code} · {attack.scenario}\n{attack.fix}")

    ctx.contract = Contract("test", repaired, parse_dsl(repaired))
    critic.run(ctx)
    assert critic.report.verdict == "accept"
    assert not critic.report.attacks and not ctx.findings
    for state in states:
        path = find_path(original_ast, state)
        assert path is not None
        before = simulate(original_ast, path, until_day=3)
        after = simulate(ctx.contract.ast, path, until_day=3)
        assert not before.ok and before.final_state == state
        assert after.ok and after.final_state == "REFUNDED"
        timeout = f"timeout 3d from {state} -> REFUNDED"
        assert timeout in repaired.splitlines()
        for index, step in enumerate(after.trace, start=1):
            print(f"{index}. {step}")
        print(f"+ {timeout}")
        print(f"Через 3 дня без действий: {before.final_state} → {after.final_state}")
    print(f"Критик: reject → {critic.report.verdict}")


@pytest.mark.parametrize("case_id", ["CR-03", "CR-13"])
def test_critic_payment_fix(case_id):
    original = next(case["dsl"] for case in CASES if case["id"] == case_id)
    repaired = (ROOT / "examples/delivery.dsl").read_text(encoding="utf-8")
    critic, ctx = run(original)
    assert ctx.contract.dsl == original
    assert critic.report.verdict == "reject"
    assert critic.report.suggested_dsl is None
    (attack,) = critic.report.attacks
    print(f"{case_id} · {attack.code} · {attack.priority}\n{attack.scenario}\n{attack.fix}")

    delivered = [("FUND", "buyer"), ("CONFIRM_DELIVERY", "buyer")]
    dispute = [*delivered, ("DISPUTE", "buyer")]
    pay = ("PAY", "system")
    resolve = ("RESOLVE_PAY", "arbiter")
    if case_id == "CR-03":
        assert attack.code == "C_DOUBLE_SPEND"
        assert "PAY из DELIVERED в DISPUTED" in attack.fix
        old = "on PAY from system: DELIVERED -> DISPUTED"
        new = "on PAY from system: DELIVERED -> SETTLED"
        events = [*delivered, pay, resolve]
        before = simulate(ctx.contract.ast, events)
        assert before.ok and before.final_state == "SETTLED"
        assert before.trace[-2:] == [
            "DELIVERED --PAY(system)--> DISPUTED",
            "DISPUTED --RESOLVE_PAY(arbiter)--> SETTLED",
        ]
        expected_error = "контракт уже завершён в состоянии SETTLED"
    else:
        assert attack.code == "C_ARBITER_AUTHORITY"
        assert "RESOLVE_PAY(buyer)" in attack.scenario and "arbiter" in attack.fix
        old = "on RESOLVE_PAY from buyer: DISPUTED -> SETTLED"
        new = "on RESOLVE_PAY from arbiter: DISPUTED -> SETTLED"
        events = [*dispute, ("RESOLVE_PAY", "buyer")]
        before = simulate(ctx.contract.ast, events)
        assert not before.ok and before.final_state == "DISPUTED"
        expected_error = "событие RESOLVE_PAY доступно только арбитру"
        assert before.error == expected_error

    for index, step in enumerate(before.trace, start=1):
        print(f"{index}. {step}")
    if before.error:
        print(f"Попытка {events[-1]} отклонена — {before.error}")
    assert original.replace(old, new) == repaired
    print(f"− {old}\n+ {new}")
    ctx.contract = Contract("test", repaired, parse_dsl(repaired))
    critic.run(ctx)
    assert critic.report.verdict == "accept"
    assert not critic.report.attacks and not ctx.findings
    after = simulate(ctx.contract.ast, events)
    assert not after.ok and after.error == expected_error
    for path in ([*delivered, pay], [*dispute, resolve]):
        result = simulate(ctx.contract.ast, path)
        assert result.ok and result.final_state == "SETTLED"
    print(f"Исходный путь после правки — {after.error}")
    print(f"Критик: reject → {critic.report.verdict}")


def test_critic_recognizes_same_arbiter_role_as_emulator():
    critic, ctx = run(GOOD_DSL.replace("as arbiter", "as Arbiter"))
    assert critic.report.verdict == "accept"
    path = find_path(ctx.contract.ast, "DISPUTED")
    assert path is not None
    assert simulate(ctx.contract.ast, [*path, ("RESOLVE_PAY", "arbiter")]).ok
