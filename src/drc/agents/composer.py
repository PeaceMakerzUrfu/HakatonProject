"""Агент 2: переводит DealSpec в DSL."""

from __future__ import annotations

from drc.agents.base import Agent
from drc.models import PipelineContext


class Composer(Agent):
    """LLM-агент. TODO(v1): генерировать DSL по specs/dsl-spec.md.

    Обязан:
    - создать ctx.contract (dsl + ast через drc.dsl.parse_dsl);
    - при ошибке парсера — Findings с кодом C_PARSE_ERROR и повторить ≤2 раз;
    - если условие не выражается в DSL — C_UNSUPPORTED_CONDITION, без выдуманного контракта.
    """

    name = "composer"

    def run(self, ctx: PipelineContext) -> None:
        raise NotImplementedError(
            "Композер ещё не реализован: см. docs/dsl-spec.md и prompts/composer.md"
        )
