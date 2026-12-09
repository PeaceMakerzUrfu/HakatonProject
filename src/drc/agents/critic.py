"""Критик v1: статический анализ графа DSL и предложения правок."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import asdict, dataclass

from drc.agents.base import Agent
from drc.dsl.ast import DSLContract
from drc.dsl.parser import DSLError, parse_dsl
from drc.models import Finding, PipelineContext, Severity

PAYMENT_EVENTS = {"PAY", "RESOLVE_PAY"}
RESOLUTION_EVENTS = {"RESOLVE_PAY", "RESOLVE_REFUND"}
SENSITIVE_EVENTS = PAYMENT_EVENTS | RESOLUTION_EVENTS | {
    "FUND", "CONFIRM_DELIVERY", "CANCEL", "DISPUTE",
}
PRIORITIES = {
    "C_ARBITER_AUTHORITY": "high",
    "C_REPEAT_FUND": "high",
    "C_RESERVED_TIMEOUT": "high",
    "C_ZERO_TIMEOUT": "medium",
    "C_TERMINAL_EDGE": "low",
}
PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}

@dataclass(frozen=True)
class Attack:
    code: str
    scenario: str
    fix: str
    severity: str = "critical"


@dataclass(frozen=True)
class CriticReport:
    attacks: tuple[Attack, ...] = ()
    suggested_dsl: str | None = None

    @property
    def verdict(self) -> str:
        return "reject" if any(a.severity == "critical" for a in self.attacks) else "accept"

    def to_dict(self) -> dict:
        return {
            "attacks": [asdict(a) for a in self.attacks],
            "suggested_dsl": self.suggested_dsl,
            "verdict": self.verdict,
        }


# Ребро: событие, актор, целевое состояние. Терминалы поглощают события.
def analyze(contract: DSLContract) -> CriticReport:
    edges: dict[str, list[tuple[str, str | None, str]]] = defaultdict(list)
    terminals = set(contract.terminals)
    for t in contract.transitions:
        if t.source not in terminals:
            edges[t.source].append((t.event, t.actor, t.target))
    for t in contract.timeouts:
        if t.source not in terminals:
            edges[t.source].append(("TIMEOUT", None, t.target))

    attacks: list[Attack] = []
    # Поиск по (состояние, уже была выплата), а не только по состоянию.
    queue = deque([(contract.initial, False, contract.initial)])
    visited = {(contract.initial, False)}
    reachable = {contract.initial: contract.initial}
    double_found = False
    while queue:
        state, paid, trace = queue.popleft()
        for event, actor, target in edges[state]:
            path = f"{trace} --{event}({actor or '-'})--> {target}"
            reachable.setdefault(target, path)
            payment = event in {"PAY", "RESOLVE_PAY"}
            if paid and payment and not double_found:
                attacks.append(Attack(
                    "C_DOUBLE_SPEND", path,
                    "Направить первую выплату в терминальное состояние SETTLED; "
                    "исключить повторный PAY/RESOLVE_PAY на том же пути.",
                ))
                double_found = True
            key = (target, paid or payment)
            if key not in visited:
                visited.add(key)
                queue.append((*key, path))

    # Обратная достижимость: обнаруживает также замкнутые циклы без выхода.
    can_finish = set(terminals)
    while True:
        previous = len(can_finish)
        can_finish.update(s for s, options in edges.items()
                          if any(target in can_finish for _, _, target in options))
        if len(can_finish) == previous:
            break
    for state, path in sorted(reachable.items()):
        if state not in can_finish:
            attacks.append(Attack(
                "C_FUND_LOCK", f"{path}; из {state} нет пути в терминал.",
                f"Предусмотреть выход из {state} к согласованному терминалу; "
                "при удержании средств — возврат по согласованному сроку.",
            ))
        elif state == "DISPUTED" and not any(
            event == "TIMEOUT" for event, _, _ in edges[state]
        ):
            attacks.append(Attack(
                "C_FUND_LOCK", f"{path}; спор может остаться без решения арбитра.",
                "Согласовать срок спора и добавить timeout из DISPUTED в REFUNDED.",
            ))

        groups: dict[str, list[tuple[str | None, str]]] = defaultdict(list)
        for event, actor, target in edges[state]:
            groups[event].append((actor, target))
        for event, options in sorted(groups.items()):
            if len(options) > 1:
                attacks.append(Attack(
                    "C_AMBIGUOUS_ACTOR",
                    f"{path}; {event} имеет несколько вариантов: {options}.",
                    f"Оставить один согласованный переход {event} из {state}; "
                    "указать уполномоченного актора или единственный таймаут.",
                ))
            elif event != "TIMEOUT" and options[0][0] is None:
                attacks.append(Attack(
                    "C_AMBIGUOUS_ACTOR", f"{path}; {event} не имеет явного актора.",
                    f"Указать from <actor> для {event} из {state} по условиям сделки.",
                ))
    return CriticReport(tuple(attacks))


class Critic(Agent):
    name = "critic"
def __init__(self) -> None:
        self.report: CriticReport | None = None

    def __init__(self) -> None:
        self.report: CriticReport | None = None

    def __init__(self) -> None:
        self.report: CriticReport | None = None

    def run(self, ctx: PipelineContext) -> None:
        try:
            if ctx.contract is None:
                raise ValueError("контракт отсутствует")
            ast = parse_dsl(ctx.contract.dsl)
            self.report = analyze(ast)
        except (DSLError, ValueError) as exc:
            self.report = CriticReport((Attack(
                "C_INVALID_CONTRACT", str(exc), "Передать корректный DSL композеру.",
            ),))
        # Повторный запуск заменяет собственные результаты, сохраняя чужие.
        ctx.findings[:] = [f for f in ctx.findings if f.source != self.name]
        ctx.findings.extend(
            Finding(a.code, Severity(a.severity),
                    f"Сценарий: {a.scenario}\nПравка: {a.fix}", self.name)
            for a in self.report.attacks
        )

    @staticmethod
    def _invalid(reason: str) -> CriticReport:
        # Парсер может включить исходную строку в ошибку.
        return CriticReport((Attack(
            "C_INVALID_CONTRACT", reason,
            "Исправить формат DSL в композере и повторить проверку.",
        ),))
