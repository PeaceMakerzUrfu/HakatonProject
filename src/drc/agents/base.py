"""Базовый интерфейс агента."""

from __future__ import annotations

from abc import ABC, abstractmethod

from drc.models import PipelineContext


class Agent(ABC):
    name = "base"

    @abstractmethod
    def run(self, ctx: PipelineContext) -> None:
        """Агент мутирует PipelineContext и ничего не возвращает."""

    def __repr__(self) -> str:
        return f"<{type(self).__name__} name={self.name}>"
