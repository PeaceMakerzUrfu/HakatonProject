"""Агент 3: детерминированный верификатор формальных свойств."""

from __future__ import annotations

from drc.agents.base import Agent
from drc.models import Finding, PipelineContext, Severity
from drc.verifier import check_all


class Verifier(Agent):
    name = "verifier"

    def run(self, ctx: PipelineContext) -> None:
        if ctx.contract is None:
            ctx.findings.append(
                Finding(
                    code="V000_NO_CONTRACT",
                    severity=Severity.CRITICAL,
                    message="контракт не сгенерирован — проверять нечего",
                    source=self.name,
                )
            )
            return
        ctx.findings.extend(check_all(ctx.contract, ctx.spec))
