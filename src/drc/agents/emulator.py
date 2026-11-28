"""Агент 5: исполняет контракт в песочнице по тестовым сценариям."""

from __future__ import annotations

from drc.agents.base import Agent
from drc.dsl.ast import DSLContract
from drc.models import Finding, PipelineContext, Severity, SimulationResult
from drc.runtime import find_path, simulate


class Emulator(Agent):
    """Прогоняет кратчайшие пути до каждого терминального состояния.

    Это детерминированная часть: LLM здесь не участвует. Сценарии от критика
    можно добавить позже через `extra_scenarios`.
    """

    name = "emulator"

    def __init__(self, extra_scenarios: dict[str, list[tuple[str, str | None]]] | None = None):
        self.extra_scenarios = extra_scenarios or {}

    def run(self, ctx: PipelineContext) -> None:
        dsl = ctx.contract.ast if ctx.contract else None
        if not isinstance(dsl, DSLContract):
            ctx.findings.append(
                Finding(
                    code="E_NO_CONTRACT",
                    severity=Severity.CRITICAL,
                    message="в песочницу передан контракт без AST",
                    source=self.name,
                )
            )
            ctx.simulation = SimulationResult(ok=False, final_state="UNKNOWN")
            return

        scenarios: dict[str, list[tuple[str, str | None]]] = {}
        for terminal in dsl.terminals:
            path = find_path(dsl, terminal)
            if path is None:
                ctx.findings.append(
                    Finding(
                        code="E_TERMINAL_UNREACHABLE",
                        severity=Severity.CRITICAL,
                        message=f"сценарий до {terminal} не найден",
                        source=self.name,
                    )
                )
                continue
            scenarios[terminal] = path
        scenarios.update(self.extra_scenarios)

        ok = bool(scenarios)
        trace: list[str] = []
        finals: list[str] = []
        for label, events in scenarios.items():
            result = simulate(dsl, events)
            if not result.ok:
                ok = False
                ctx.findings.append(
                    Finding(
                        code="E_SIMULATION_FAILED",
                        severity=Severity.CRITICAL,
                        message=f"сценарий {label}: {result.error}",
                        source=self.name,
                    )
                )
            finals.append(f"{label}={result.final_state}")
            trace.extend(result.trace)

        ctx.simulation = SimulationResult(
            ok=ok,
            final_state=", ".join(finals) or "UNKNOWN",
            trace=trace,
            error=None if ok else "не все сценарии завершились корректно",
        )
