import json
from dataclasses import replace
from pathlib import Path

from drc.agents.base import Agent
from drc.agents.emulator import Emulator
from drc.cli import main
from drc.dsl import parse_dsl
from drc.models import Contract, Finding, PipelineContext, Severity
from drc.pipeline import AGENT_ORDER, build_verdict, run_pipeline

from conftest import GOOD_DSL

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_agent_order():
    assert [cls.__name__ for cls in AGENT_ORDER] == [
        "Interviewer",
        "Composer",
        "Verifier",
        "Critic",
        "Emulator",
    ]


def test_fake_agents_run_in_order():
    visited: list[str] = []

    class Recorder(Agent):
        def __init__(self, name):
            self.name = name

        def run(self, ctx):
            visited.append(self.name)

    verdict = run_pipeline("любая фраза", agents=[Recorder("a"), Recorder("b")])
    assert visited == ["a", "b"]
    assert not verdict.accepted


def test_critical_finding_blocks_verdict():
    ctx = PipelineContext(raw_text="", case_id="trap")
    ctx.contract = Contract(case_id="trap", dsl="", ast=parse_dsl(GOOD_DSL))
    ctx.findings.append(
        Finding("C_TEST", Severity.CRITICAL, "тестовая атака", source="critic")
    )
    verdict = build_verdict(ctx)
    assert not verdict.accepted
    assert verdict.blocking_findings[0].code == "C_TEST"


def test_verdict_dict_is_json_ready():
    ctx = PipelineContext(raw_text="", case_id="ok")
    verdict = build_verdict(ctx)
    data = verdict.to_dict()
    assert data["case_id"] == "ok"
    assert data["accepted"] is False
    assert data["simulation"] is None


def test_emulator_rejects_partly_reachable_contract(good_contract):
    dsl = replace(good_contract, terminals=[*good_contract.terminals, "UNREACHABLE"])
    ctx = PipelineContext(raw_text="", contract=Contract(case_id="test", dsl="", ast=dsl))
    Emulator().run(ctx)
    assert ctx.simulation is not None
    assert not ctx.simulation.ok
    assert any(f.code == "E_TERMINAL_UNREACHABLE" for f in ctx.findings)


def test_delivery_demo_shows_all_supported_scenarios(capsys):
    assert main(["check", str(EXAMPLES / "delivery.dsl")]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["accepted"]
    simulation = report["simulation"]
    assert simulation["ok"]
    assert "SETTLED=SETTLED" in simulation["final_state"]
    assert "REFUNDED=REFUNDED" in simulation["final_state"]
    trace = "\n".join(simulation["trace"])
    for event in (
        "CANCEL(buyer)",
        "TIMEOUT(7d)",
        "TIMEOUT(3d)",
        "DISPUTE(buyer)",
        "RESOLVE_PAY(arbiter)",
        "RESOLVE_REFUND(arbiter)",
    ):
        assert event in trace


def test_dispute_demo_rejects_closed_cycle_even_with_reachable_finals(capsys):
    assert main(["check", str(EXAMPLES / "dispute_without_exit.dsl")]) == 1
    report = json.loads(capsys.readouterr().out)
    assert not report["accepted"]
    codes = {finding["code"] for finding in report["findings"]}
    assert "V004_UNREACHABLE_TERMINAL" not in codes
    assert "V003_DEADLOCK_STATE" in codes
    assert "E_SIMULATION_FAILED" in codes
    assert not report["simulation"]["ok"]


def test_scenarios_cli_reports_all_cases(tmp_path):
    data = EXAMPLES.parent / "data" / "escrow-scenarios.json"
    assert main(["scenarios", "--data", str(data), "--out-dir", str(tmp_path)]) == 0
    output = tmp_path / "escrow_scenarios.json"
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["total"] == report["passed"] == 50
    assert 0 < report["accepted"] < 50
    table = output.with_suffix(".md").read_text(encoding="utf-8")
    assert "50 из 50" in table and "conditional-10" in table


def test_scenarios_cli_reports_a_mismatched_expectation(tmp_path):
    dataset = {
        "contracts": {"delivery": GOOD_DSL.splitlines()},
        "cases": [
            {
                "id": "wrong-expectation",
                "name": "Возврат по таймауту",
                "class": "delivery",
                "contract": "delivery",
                "events": [[0, "FUND", "buyer"]],
                "until_day": 7,
                "expected": {"accepted": True, "final_state": "SETTLED"},
            }
        ],
    }
    data = tmp_path / "cases.json"
    data.write_text(json.dumps(dataset), encoding="utf-8")
    assert main(["scenarios", "--data", str(data), "--out-dir", str(tmp_path)]) == 1
    report = json.loads((tmp_path / "escrow_scenarios.json").read_text(encoding="utf-8"))
    assert report["results"][0]["actual"]["final_state"] == "REFUNDED"
    assert report["results"][0]["differences"] == ["конечное состояние"]
