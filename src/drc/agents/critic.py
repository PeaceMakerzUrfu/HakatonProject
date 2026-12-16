"""Статический анализ графа DSL и предложения правок."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import asdict, dataclass

from drc.agents.base import Agent
from drc.dsl.ast import DSLContract, Timeout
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

    @property
    def priority(self) -> str:
        return PRIORITIES.get(self.code, "critical")


@dataclass(frozen=True)
class CriticReport:
    attacks: tuple[Attack, ...] = ()
    suggested_dsl: str | None = None

    @property
    def verdict(self) -> str:
        return "reject" if any(a.severity == "critical" for a in self.attacks) else "accept"

    def to_dict(self) -> dict:
        return {
            "attacks": [{**asdict(a), "priority": a.priority} for a in self.attacks],
            "suggested_dsl": self.suggested_dsl,
            "verdict": self.verdict,
        }


def analyze(contract: DSLContract) -> CriticReport:
    """Находит проблемы на достижимых путях и сортирует правки по приоритету."""
    edges: dict[str, list[tuple[str, str | None, str]]] = defaultdict(list)
    timeouts: dict[str, list[Timeout]] = defaultdict(list)
    reserved_sources: set[str] = set()
    terminal_sources: set[str] = set()
    terminals = set(contract.terminals)
    arbiters = contract.arbiters

    for transition in contract.transitions:
        if transition.source in terminals:
            terminal_sources.add(transition.source)
        elif transition.event == "TIMEOUT":
            reserved_sources.add(transition.source)
        else:
            edges[transition.source].append((transition.event, transition.actor, transition.target))
    for timeout in contract.timeouts:
        if timeout.source in terminals:
            terminal_sources.add(timeout.source)
        else:
            timeouts[timeout.source].append(timeout)
    # Как и эмулятор, граф учитывает только однозначный таймаут.
    for state, options in timeouts.items():
        if len(options) == 1:
            edges[state].append(("TIMEOUT", None, options[0].target))

    attacks: list[Attack] = []
    # Храним первую выплату для адресной правки. Для обхода важен только её факт.
    queue = deque([(contract.initial, None, False, contract.initial)])
    visited = {(contract.initial, False, False)}
    reachable = {contract.initial: contract.initial}
    double_found = False
    funding_found = False
    while queue:
        state, first_payment, funded, trace = queue.popleft()
        for event, actor, target in edges[state]:
            path = f"{trace} --{event}({actor or '-'})--> {target}"
            reachable.setdefault(target, path)
            payment = first_payment
            funding = event == "FUND" and state != target
            if event in PAYMENT_EVENTS and first_payment is None:
                payment = f"{event} из {state} в {target}"
            elif event in PAYMENT_EVENTS and not double_found:
                attacks.append(Attack(
                    "C_DOUBLE_SPEND",
                    f"{path}. После первой выплаты доступна вторая через {event} из {state}.",
                    f"Изменить переход {first_payment}. Направить первую выплату "
                    "в согласованный терминал, чтобы исключить повторную выплату на этом пути.",
                ))
                double_found = True
            if funded and funding and not funding_found:
                attacks.append(Attack(
                    "C_REPEAT_FUND", path,
                    f"Убрать повторный переход FUND из {state} или исключить достижимость "
                    "этого перехода после первого удержания.",
                ))
                funding_found = True
            key = (target, payment is not None, funded or funding)
            if key not in visited:
                visited.add(key)
                queue.append((target, payment, funded or funding, path))

    predecessors: dict[str, set[str]] = defaultdict(set)
    for state, options in edges.items():
        for _, _, target in options:
            predecessors[target].add(state)
    can_finish = set(terminals)
    pending = deque(terminals)
    while pending:
        for state in predecessors[pending.popleft()] - can_finish:
            can_finish.add(state)
            pending.append(state)

    for state, path in sorted(reachable.items()):
        if state in terminals:
            if state in terminal_sources:
                attacks.append(Attack(
                    "C_TERMINAL_EDGE", f"{path}; из терминала {state} объявлен исходящий переход.",
                    f"Удалить исходящие переходы и таймауты из {state}.", Severity.INFO.value,
                ))
            continue

        options = timeouts.get(state, [])
        if state == "DISPUTED" and (len(options) != 1 or options[0].target not in terminals):
            reason = (
                f"из {state} нет пути в терминал" if state not in can_finish
                else "у спора нет однозначного таймаута до терминала"
            )
            attacks.append(Attack(
                "C_FUND_LOCK", f"{path}; {reason}.",
                "Согласовать срок и исход спора, затем задать единый timeout из DISPUTED "
                "напрямую в согласованный терминал.",
            ))
        elif state not in can_finish:
            attacks.append(Attack(
                "C_FUND_LOCK", f"{path}; из {state} нет пути в терминал.",
                f"Добавить выход из {state} в согласованный терминал. "
                f"Для возврата при бездействии согласовать срок и настроить один timeout из {state}.",
            ))
        if len(options) > 1:
            attacks.append(Attack(
                "C_AMBIGUOUS_ACTOR", f"{path}; из {state} задано несколько таймаутов.",
                f"Оставить один согласованный таймаут из {state}.",
            ))
        elif options and options[0].days == 0:
            attacks.append(Attack(
                "C_ZERO_TIMEOUT", f"{path}; из {state} задан таймаут 0d.",
                f"Подтвердить немедленный исход или указать согласованный положительный срок "
                f"таймаута из {state}.", Severity.WARNING.value,
            ))
        if state in reserved_sources:
            attacks.append(Attack(
                "C_RESERVED_TIMEOUT", f"{path}; объявление on TIMEOUT не исполняется.",
                f"Удалить on TIMEOUT из {state}. Если требуется автоматический выход, "
                "использовать единственную команду timeout с согласованным сроком и исходом.",
            ))

        groups: dict[str, list[tuple[str | None, str]]] = defaultdict(list)
        for event, actor, target in edges[state]:
            if event == "TIMEOUT":
                continue
            groups[event].append((actor, target))
            if event in RESOLUTION_EVENTS and actor not in arbiters:
                attacks.append(Attack(
                    "C_ARBITER_AUTHORITY",
                    f"{path}. В DSL указан переход {event}({actor or '-'}) из {state} в {target}. "
                    "Эмулятор отклонит действие участника без роли arbiter.",
                    f"Для {event} из {state} указать идентификатор согласованного участника "
                    "с ролью arbiter.",
                ))
        for event, alternatives in sorted(groups.items()):
            missing_actor = any(actor is None for actor, _ in alternatives)
            different_targets = len({target for _, target in alternatives}) > 1
            ambiguous = len(alternatives) > 1 and (event in SENSITIVE_EVENTS or different_targets)
            if missing_actor or ambiguous:
                attacks.append(Attack(
                    "C_AMBIGUOUS_ACTOR",
                    f"{path}; у {event} не указан актор или есть неоднозначные варианты: "
                    f"{alternatives}.",
                    f"Уточнить согласованного актора и исход {event} из {state}. "
                    "Для разных исходов использовать разные имена событий.",
                ))
    attacks.sort(key=lambda attack: PRIORITY_ORDER[attack.priority])
    return CriticReport(tuple(attacks))


class Critic(Agent):
    name = "critic"

    def __init__(self) -> None:
        self.report: CriticReport | None = None

    def run(self, ctx: PipelineContext) -> None:
        try:
            if ctx.contract is None:
                raise ValueError("контракт отсутствует")
            if not isinstance(ctx.contract.dsl, str):
                raise ValueError("DSL должен быть строкой")
            ast = parse_dsl(ctx.contract.dsl)
        except DSLError as exc:
            self.report = self._invalid(f"ошибка формата DSL, строка {exc.line or 'не определена'}")
        except ValueError:
            self.report = self._invalid("контракт отсутствует или содержит недопустимые данные")
        else:
            self.report = analyze(ast)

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
