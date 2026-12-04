"""Агент 5: исполняет контракт в песочнице по тестовым сценариям."""

from __future__ import annotations

from drc.agents.base import Agent
from drc.dsl.ast import DSLContract
from drc.models import Finding, PipelineContext, Severity, SimulationResult
from drc.runtime.escrow import MAX_STEPS, Event, Scenario, build_scenarios, simulate


class Emulator(Agent):
    """Прогоняет штатные и дополнительные сценарии в песочнице."""

    name = "emulator"

    def __init__(self, extra_scenarios: dict[str, list[Event]] | None = None):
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

        scenarios = build_scenarios(dsl)
        names = {scenario.name for scenario in scenarios}
        for name, events in self.extra_scenarios.items():
            label = f"extra:{name}" if name in names else name
            scenarios.append(Scenario(label, events))

        ok = bool(dsl.terminals)
        trace: list[str] = []
        finals: list[str] = []
        for scenario in scenarios:
            if scenario.events is None:
                ok = False
                ctx.findings.append(
                    Finding(
                        code="E_TERMINAL_UNREACHABLE",
                        severity=Severity.CRITICAL,
                        message=f"сценарий до {scenario.name} за {MAX_STEPS} шагов не найден",
                        source=self.name,
                    )
                )
                continue

            result = simulate(dsl, scenario.events)
            error = result.error
            if (
                result.ok
                and scenario.expected_terminal is not None
                and scenario.expected_terminal != result.final_state
            ):
                error = f"ожидалось {scenario.expected_terminal}, получено {result.final_state}"
            if error is not None:
                ok = False
                ctx.findings.append(
                    Finding(
                        code="E_SIMULATION_FAILED",
                        severity=Severity.CRITICAL,
                        message=f"сценарий {scenario.name}: {error}",
                        source=self.name,
                    )
                )
            finals.append(f"{scenario.name}={result.final_state}")
            trace.extend(result.trace)

        ctx.simulation = SimulationResult(
            ok=ok,
            final_state=", ".join(finals) or "UNKNOWN",
            trace=trace,
            error=None if ok else "не все сценарии завершились корректно",
        )
