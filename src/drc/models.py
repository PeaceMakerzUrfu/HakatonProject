"""Общие модели данных, которыми обмениваются агенты конвейера."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class DealClass(str, Enum):
    DELIVERY = "delivery"
    SERVICE = "service"
    RENT = "rent"
    ESCROW = "escrow"
    CONDITIONAL = "conditional"
    TRAP_DEADLOCK = "trap_deadlock"
    TRAP_AMBIGUITY = "trap_ambiguity"
    TRAP_DOUBLE_SPEND = "trap_double_spend"


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass(frozen=True)
class Party:
    name: str
    role: str
    identifier: str = ""


@dataclass
class Clause:
    trigger: str
    action: str
    deadline_days: int | None = None


@dataclass
class DealSpec:
    """Структурированное условие сделки, результат работы Интервьюера."""

    case_id: str
    raw_text: str
    deal_class: DealClass
    parties: list[Party] = field(default_factory=list)
    amount: int | None = None
    currency: str = "RUB"
    clauses: list[Clause] = field(default_factory=list)
    deadline_days: int | None = None

    def missing_fields(self) -> list[str]:
        missing: list[str] = []
        if not self.parties:
            missing.append("parties")
        if self.amount is None or self.amount <= 0:
            missing.append("amount")
        if not self.clauses:
            missing.append("conditions")
        if self.deadline_days is None:
            missing.append("deadline")
        return missing


@dataclass
class Contract:
    """DSL-контракт. В `ast` лежит drc.dsl.ast.DSLContract."""

    case_id: str
    dsl: str
    ast: Any = None


@dataclass(frozen=True)
class Finding:
    code: str
    severity: Severity
    message: str
    source: str


@dataclass
class SimulationResult:
    ok: bool
    final_state: str
    trace: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class PipelineContext:
    raw_text: str
    case_id: str = "manual"
    deal_class: DealClass | None = None
    spec: DealSpec | None = None
    contract: Contract | None = None
    findings: list[Finding] = field(default_factory=list)
    simulation: SimulationResult | None = None


@dataclass
class Verdict:
    case_id: str
    accepted: bool = False
    findings: list[Finding] = field(default_factory=list)
    simulation: SimulationResult | None = None

    @property
    def blocking_findings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity is Severity.CRITICAL]

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "accepted": self.accepted,
            "findings": [
                {
                    "code": f.code,
                    "severity": f.severity.value,
                    "message": f.message,
                    "source": f.source,
                }
                for f in self.findings
            ],
            "simulation": (
                {
                    "ok": self.simulation.ok,
                    "final_state": self.simulation.final_state,
                    "trace": self.simulation.trace,
                    "error": self.simulation.error,
                }
                if self.simulation
                else None
            ),
        }
