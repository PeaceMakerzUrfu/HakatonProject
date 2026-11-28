"""Сборка пайплайна и финальный вердикт."""

from __future__ import annotations

from drc.agents.base import Agent
from drc.agents.composer import Composer
from drc.agents.critic import Critic
from drc.agents.emulator import Emulator
from drc.agents.interviewer import Interviewer
from drc.agents.verifier import Verifier
from drc.models import PipelineContext, Severity, Verdict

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
