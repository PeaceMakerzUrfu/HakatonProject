from drc.agents.base import Agent
from drc.dsl import parse_dsl
from drc.models import Contract, Finding, PipelineContext, Severity
from drc.pipeline import AGENT_ORDER, build_verdict, run_pipeline

from conftest import GOOD_DSL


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
