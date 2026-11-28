"""Агент 4: ищет уязвимости и атаки на контракт."""

from __future__ import annotations

from drc.agents.base import Agent
from drc.models import PipelineContext


class Critic(Agent):
    """LLM-агент + библиотека атак из docs/architecture.md.

    TODO(v1):
    - проверить контракт на двойную трату, зависание, неоднозначность;
    - вернуть Findings с source='critic' и предложить правку DSL;
    - не менять ctx.contract напрямую — правку применяет композер.
    """

    name = "critic"

    def run(self, ctx: PipelineContext) -> None:
        raise NotImplementedError(
            "Критик ещё не реализован: см. docs/architecture.md и prompts/critic.md"
        )
