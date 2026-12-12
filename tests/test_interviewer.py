
"""Тесты агента Interviewer без реальных запросов к GigaChat."""

import json

import pytest

from drc.agents.interviewer import Interviewer
from drc.llm.gigachat import GigaChatError
from drc.models import DealClass, PipelineContext, Severity


class FakeGigaChatClient:
    """Подменяет GigaChat и возвращает подготовленные ответы."""

    def __init__(self, responses: list[str]) -> None:
        self.responses = responses
        self.calls: list[list[dict[str, str]]] = []

    def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> str:
        self.calls.append(messages)

        if not self.responses:
            raise AssertionError("Закончились подготовленные ответы")

        return self.responses.pop(0)


def make_response(
    *,
    deal_class: str | None = "delivery",
    amount: int | None = 5000,
    currency: str | None = "RUB",
    deadline_days: int | None = 3,
    need_clarification: bool = False,
    question: str | None = None,
    user_declined: bool = False,
) -> str:
    """Создаёт JSON в формате ответа промпта Interviewer."""

    return json.dumps(
        {
            "case_id": "test-case",
            "deal_class": deal_class,
            "fields": {
                "amount": amount,
                "currency": currency,
                "parties": [
                    {
                        "name": "Иван",
                        "role": "seller",
                        "identifier": "",
                    }
                ],
                "clauses": [
                    {
                        "trigger": "Подтверждение доставки",
                        "action": "Перевести деньги Ивану",
                        "deadline_days": deadline_days,
                    }
                ],
                "deadline_days": deadline_days,
            },
            "missing": [],
            "need_clarification": need_clarification,
            "question": question,
            "user_declined": user_declined,
        },
        ensure_ascii=False,
    )


def make_context() -> PipelineContext:
    return PipelineContext(
        raw_text="Хочу перевести Ивану 5000 рублей после доставки товара.",
        case_id="test-case",
    )


def test_run_extracts_deal_spec() -> None:
    client = FakeGigaChatClient([make_response()])
    interviewer = Interviewer(client=client)
    ctx = make_context()

    interviewer.run(ctx)

    assert ctx.spec is not None
    assert ctx.spec.deal_class is DealClass.DELIVERY
    assert ctx.spec.amount == 5000
    assert ctx.spec.currency == "RUB"
    assert ctx.spec.parties[0].name == "Иван"
    assert ctx.spec.deadline_days == 3
    assert interviewer.need_clarification is False


def test_run_returns_clarification_question() -> None:
    client = FakeGigaChatClient(
        [
            make_response(
                deadline_days=None,
                need_clarification=True,
                question="В течение какого срока выполнить доставку?",
            )
        ]
    )
    interviewer = Interviewer(client=client)
    ctx = make_context()

    interviewer.run(ctx)

    assert interviewer.need_clarification is True
    assert interviewer.question == "В течение какого срока выполнить доставку?"
    assert ctx.spec is not None
    assert ctx.spec.deadline_days is None


def test_answer_passes_previous_history_to_next_request() -> None:
    client = FakeGigaChatClient(
        [
            make_response(
                deadline_days=None,
                need_clarification=True,
                question="Какой срок доставки?",
            ),
            make_response(deadline_days=3),
        ]
    )
    interviewer = Interviewer(client=client)
    ctx = make_context()

    interviewer.run(ctx)
    interviewer.answer(ctx, "Доставка должна быть выполнена за три дня.")

    assert len(client.calls) == 2
    second_prompt = client.calls[1][0]["content"]

    assert "Доставка должна быть выполнена за три дня." in second_prompt
    assert "Какой срок доставки?" in second_prompt
    assert ctx.spec is not None
    assert ctx.spec.deadline_days == 3
    assert interviewer.need_clarification is False


def test_unknown_deal_class_does_not_clear_existing_spec() -> None:
    client = FakeGigaChatClient(
        [
            make_response(),
            make_response(deal_class=None),
        ]
    )
    interviewer = Interviewer(client=client)
    ctx = make_context()

    interviewer.run(ctx)
    original_spec = ctx.spec

    interviewer.answer(ctx, "Уточнение")

    assert ctx.deal_class == DealClass.DELIVERY
    assert ctx.spec == original_spec


def test_user_declined_adds_warning_finding() -> None:
    client = FakeGigaChatClient(
        [
            make_response(
                amount=None,
                need_clarification=True,
                question="Какова сумма сделки?",
                user_declined=True,
            )
        ]
    )
    interviewer = Interviewer(client=client)
    ctx = make_context()

    interviewer.run(ctx)

    declined_findings = [
        finding
        for finding in ctx.findings
        if finding.code == "INTERVIEWER_DECLINED"
    ]

    assert len(declined_findings) == 1
    assert declined_findings[0].severity is Severity.WARNING


def test_invalid_json_raises_gigachat_error() -> None:
    client = FakeGigaChatClient(["Это не JSON"])
    interviewer = Interviewer(client=client)
    ctx = make_context()

    with pytest.raises(GigaChatError):
        interviewer.run(ctx)
