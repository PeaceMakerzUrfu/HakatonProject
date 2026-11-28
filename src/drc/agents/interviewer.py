"""Агент 1: уточняет условия сделки и извлекает DealSpec."""

from __future__ import annotations

from drc.agents.base import Agent
from drc.models import PipelineContext


class Interviewer(Agent):
    """LLM-агент. TODO(v1): реализовать диалог и валидацию JSON-ответа.

    Обязан:
    - задать уточняющие вопросы, если не хватает суммы/срока/сторон/условия;
    - заполнить ctx.spec и ctx.deal_class;
    - добавить Finding с severity WARNING, если пользователь отказался уточнять;
    - не выдумывать значения от себя.

    Схема вывода и промпт: src/drc/llm/prompts/interviewer.md
    """

    name = "interviewer"

    def run(self, ctx: PipelineContext) -> None:
        raise NotImplementedError(
            "Интервьюер ещё не реализован: см. src/drc/llm/prompts/interviewer.md"
        )
