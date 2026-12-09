"""Сборка пайплайна и финальный вердикт."""

from __future__ import annotations

from collections.abc import Sequence

from drc.agents.base import Agent
from drc.agents.composer import Composer
from drc.agents.critic import Critic
from drc.agents.emulator import Emulator
from drc.agents.interviewer import Interviewer
from drc.agents.verifier import Verifier
from drc.dsl import DSLError, parse_dsl
from drc.models import Contract, DealSpec, Finding, PipelineContext, Severity, Verdict
from drc.runtime import TimedEvent, simulate
from drc.runtime.escrow import Event

AGENT_ORDER = (Interviewer, Composer, Verifier, Critic, Emulator)


def build_verdict(ctx: PipelineContext) -> Verdict:
    """Fail-closed: принимаем только при отсутствии CRITICAL и успешной эмуляции."""
    critical = [f for f in ctx.findings if f.severity is Severity.CRITICAL]
    accepted = (
        ctx.contract is not None
        and not critical
        and ctx.simulation is not None
        and ctx.simulation.ok
    )
    return Verdict(
        case_id=ctx.case_id,
        accepted=accepted,
        findings=list(ctx.findings),
        simulation=ctx.simulation,
    )


def check_dsl(
    source: str,
    case_id: str | None = None,
    *,
    spec: DealSpec | None = None,
    events: Sequence[Event | TimedEvent] | None = None,
    until_day: int | None = None,
) -> Verdict:
    """Проверяет готовый DSL и исполняет заданный или стандартные сценарии."""
    try:
        dsl = parse_dsl(source)
    except DSLError as error:
        return Verdict(
            case_id=case_id or "invalid_dsl",
            findings=[Finding(error.code, Severity.CRITICAL, str(error), "parser")],
        )

    ctx = PipelineContext(raw_text=source, case_id=case_id or dsl.title, spec=spec)
    ctx.contract = Contract(case_id=ctx.case_id, dsl=source, ast=dsl)
    Verifier().run(ctx)
    if events is None and until_day is None:
        Emulator().run(ctx)
    else:
        result = simulate(dsl, events or (), until_day=until_day)
        ctx.simulation = result
        if not result.ok:
            ctx.findings.append(
                Finding(
                    "E_SIMULATION_FAILED",
                    Severity.CRITICAL,
                    result.error or "сценарий не завершился",
                    Emulator.name,
                )
            )
    return build_verdict(ctx)


def run_pipeline(
    raw_text: str,
    case_id: str = "manual",
    agents: list[Agent] | None = None,
) -> Verdict:
    """Прогоняет агентов по порядку Интервьюер → ... → Эмулятор.

    По умолчанию используются реальные классы агентов; LLM-агенты пока
    выбрасывают NotImplementedError — подставьте свои реализации через
    `agents` для тестирования конвейера.
    """
    ctx = PipelineContext(raw_text=raw_text, case_id=case_id)
    for agent in agents if agents is not None else [cls() for cls in AGENT_ORDER]:
        agent.run(ctx)
    return build_verdict(ctx)
