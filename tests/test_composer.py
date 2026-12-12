import json
from dataclasses import replace

import pytest

from conftest import GOOD_DSL
from drc.agents.composer import Composer
from drc.agents.critic import Critic
from drc.agents.emulator import Emulator
from drc.agents.verifier import Verifier
from drc.llm import GigaChatError
from drc.models import Clause, Contract, DealClass, DealSpec, Finding, Party, PipelineContext, Severity
from drc.pipeline import build_verdict


class FakeClient:
    def __init__(self, *answers):
        self.answers = iter(answers)
        self.calls = []

    def chat(self, messages, temperature=0.0, max_tokens=2048):
        self.calls.append((messages, temperature))
        answer = next(self.answers)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def spec():
    return DealSpec("delivery-test", "Доставка ноутбука", DealClass.DELIVERY,
                    [Party("Иван", "buyer", "buyer"), Party("Магазин", "seller", "seller"),
                     Party("Арбитраж", "arbiter", "arbiter")], 45000, "RUB",
                    [Clause("CONFIRM_DELIVERY", "PAY", 7)], 7)


def run(spec, *answers):
    ctx = PipelineContext(raw_text="", case_id="delivery-test", spec=spec)
    client = FakeClient(*answers)
    agent = Composer(client)
    agent.run(ctx)
    return ctx, agent, client


def test_composer_success(spec):
    ctx, agent, client = run(spec, GOOD_DSL)
    assert ctx.contract.case_id == spec.case_id
    assert ctx.contract.ast.amount == spec.amount
    assert ctx.contract.dsl == GOOD_DSL.strip()
    assert not ctx.findings
    assert agent.attempts[0].status == "parsed"
    messages, temp = client.calls[0]
    assert temp == 0
    assert json.loads(messages[1]["content"])["parties"][0]["name"] == "Иван"
    assert "Prompt v5" in messages[0]["content"]


def test_retry_passes_error_and_keeps_original_spec(spec):
    ctx, agent, client = run(spec, GOOD_DSL.replace("RUB", "USD"), GOOD_DSL)
    assert ctx.contract.ast.currency == "RUB"
    assert len(client.calls) == 2
    assert len(client.calls[0][0]) == 2
    second = client.calls[1][0]
    assert second[1] == client.calls[0][0][1]
    feedback = json.loads(second[-1]["content"])["parser_error"]
    assert feedback["code"] == "E_INVALID_CURRENCY" and feedback["line"] > 0
    assert ctx.findings[0].code == "C_PARSE_ERROR"
    assert ctx.findings[0].severity is Severity.WARNING
    assert agent.attempts[0].error_code == "E_INVALID_CURRENCY"


def test_two_retries_maximum(spec):
    ctx, agent, client = run(spec, "", "wrong", GOOD_DSL)
    assert ctx.contract is not None
    assert len(client.calls) == len(agent.attempts) == 3
    assert all(f.severity is Severity.WARNING for f in ctx.findings)


def test_exhausted_retries_fail_closed(spec):
    ctx, agent, client = run(spec, "bad", "bad", "bad", GOOD_DSL)
    assert ctx.contract is None
    assert len(client.calls) == 3
    assert ctx.findings[-1].severity is Severity.CRITICAL
    assert ctx.findings[-1].code == "C_PARSE_ERROR"
    assert not build_verdict(ctx).accepted


def test_unsupported(spec):
    ctx, _, client = run(spec, "C_UNSUPPORTED_CONDITION: внешний банковский API")
    assert ctx.contract is None and len(client.calls) == 1
    assert ctx.findings[0].code == "C_UNSUPPORTED_CONDITION"
    assert ctx.findings[0].severity is Severity.CRITICAL


def test_unsupported_after_retry(spec):
    ctx, _, client = run(spec, "invalid", "C_UNSUPPORTED_CONDITION: частичная выплата")
    assert ctx.contract is None and len(client.calls) == 2
    assert ctx.findings[-1].code == "C_UNSUPPORTED_CONDITION"


def test_api_error(spec):
    ctx, agent, client = run(spec, GigaChatError("secret test"))
    assert ctx.contract is None and len(client.calls) == 1
    assert ctx.findings[0].code == "C_LLM_ERROR"
    assert "secret" not in ctx.findings[0].message
    assert agent.attempts[0].status == "api_error"


@pytest.mark.parametrize("fields, code", [
    ({"currency": "USD"}, "C_UNSUPPORTED_CONDITION"),
    ({"deadline_days": 0}, "C_UNSUPPORTED_CONDITION"),
    ({"amount": 0}, "C_INCOMPLETE_SPEC"),
    ({"amount": 1.5}, "C_UNSUPPORTED_CONDITION"),
    ({"clauses": []}, "C_INCOMPLETE_SPEC"),
    ({"parties": []}, "C_INCOMPLETE_SPEC"),
])
def test_invalid_spec(spec, fields, code):
    ctx, _, client = run(replace(spec, **fields))
    assert ctx.contract is None and not client.calls
    assert ctx.findings[0].code == code


def test_missing_spec():
    ctx, _, client = run(None)
    assert ctx.contract is None and not client.calls
    assert ctx.findings[0].code == "C_MISSING_SPEC"


def test_rerun_resets_own_state(spec):
    ctx = PipelineContext(raw_text="", spec=spec, contract=Contract("old", "old"))
    external = Finding("V_TEST", Severity.WARNING, "external", "verifier")
    ctx.findings.extend([external, Finding("old", Severity.CRITICAL, "old", "composer")])
    composer = Composer(FakeClient("invalid", GOOD_DSL, GigaChatError("error")))
    composer.run(ctx)
    assert ctx.contract is not None and external in ctx.findings
    composer.run(ctx)
    assert ctx.contract is None
    assert [f.code for f in ctx.findings] == ["V_TEST", "C_LLM_ERROR"]


def test_fenced_answer_is_retried(spec):
    ctx, _, client = run(spec, "```dsl\n" + GOOD_DSL + "\n```", GOOD_DSL)
    assert ctx.contract is not None and len(client.calls) == 2


def test_real_downstream_agents_accept_recovered_contract(spec):
    ctx, _, _ = run(spec, "bad", GOOD_DSL)
    for agent in (Verifier(), Critic(), Emulator()):
        agent.run(ctx)
    assert build_verdict(ctx).accepted


def test_syntax_success_does_not_override_verifier(spec):
    ctx, _, _ = run(spec, GOOD_DSL.replace("45000", "50000"))
    assert ctx.contract is not None
    Verifier().run(ctx)
    Emulator().run(ctx)
    assert not build_verdict(ctx).accepted
    assert any(f.code == "V006_AMOUNT_MISMATCH" for f in ctx.findings)


def test_normalizes_translated_from_keyword(spec):
    bad_dsl = GOOD_DSL.replace("on FUND from buyer", "on FUND от buyer")
    ctx, agent, client = run(spec, bad_dsl)
    assert ctx.contract is not None
    assert agent.attempts[0].error_code == "E_PARSE_LINE"
    assert agent.attempts[0].status == "parsed_normalized"
    assert len(client.calls) == 1
    assert ctx.contract.dsl == GOOD_DSL.strip()
    assert agent.responses[0] == bad_dsl


def test_interleaved_timeout_is_normalized_without_retry(spec):
    timeout = "timeout 7d from FUNDED -> REFUNDED"
    fund = "on FUND from buyer: CREATED -> FUNDED"
    bad = GOOD_DSL.replace(timeout + "\n", "").replace(fund, fund + "\n" + timeout)
    ctx, agent, client = run(spec, bad)
    assert ctx.contract is not None and ctx.contract.dsl == GOOD_DSL.strip()
    assert len(client.calls) == 1
    assert agent.responses == [bad]
    assert agent.attempts[0].status == "parsed_normalized"
    assert agent.attempts[0].error_code == "E_INVALID_ORDER"
    assert ctx.findings[0].code == "C_DSL_NORMALIZED"
    assert ctx.findings[0].severity is Severity.WARNING
    for downstream in (Verifier(), Critic(), Emulator()):
        downstream.run(ctx)
    assert build_verdict(ctx).accepted


@pytest.mark.parametrize("replacement", [
    ("on PAY from system", "on PAY from unknown"),
    ("timeout 3d", "timeout 0d"),
    ("terminal SETTLED REFUNDED", "terminal SETTLED SETTLED"),
])
def test_normalization_never_bypasses_other_errors(spec, replacement):
    timeout = "timeout 7d from FUNDED -> REFUNDED"
    fund = "on FUND from buyer: CREATED -> FUNDED"
    bad = GOOD_DSL.replace(timeout + "\n", "").replace(fund, fund + "\n" + timeout)
    bad = bad.replace(*replacement)
    ctx, agent, client = run(spec, bad, GOOD_DSL)
    assert len(client.calls) == 2
    assert agent.attempts[0].status == "parse_error"
    assert ctx.contract.dsl == GOOD_DSL.strip()
    assert "ALL on lines before ANY timeout" in json.loads(client.calls[1][0][-1]["content"])["task"]


def test_normalization_does_not_move_commands_across_other_sections(spec):
    fund = "on FUND from buyer: CREATED -> FUNDED"
    bad = GOOD_DSL.replace(fund + "\n", "") + fund + "\n"
    ctx, agent, client = run(spec, bad, bad, bad)
    assert ctx.contract is None and len(client.calls) == 3
    assert all(a.status == "parse_error" for a in agent.attempts)


def test_api_status_is_safe_to_report(spec):
    ctx, agent, _ = run(spec, GigaChatError('GigaChat HTTP 429'))
    assert agent.attempts[0].message == 'HTTP 429'
    assert 'HTTP 429' in ctx.findings[0].message
