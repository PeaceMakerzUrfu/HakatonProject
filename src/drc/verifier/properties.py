"""Формальные проверки графа контракта и соответствия DealSpec."""

from __future__ import annotations

from collections import Counter, deque
from typing import TYPE_CHECKING

from drc.dsl.ast import ARBITRATION_EVENTS, DSLContract
from drc.models import DealSpec, Finding, Severity

if TYPE_CHECKING:
    from drc.models import Contract


ROLE_ALIASES = {
    "customer": "buyer",
    "tenant": "buyer",
    "provider": "seller",
    "lessor": "seller",
}


def _finding(code: str, severity: Severity, message: str) -> Finding:
    return Finding(code=code, severity=severity, message=message, source="verifier")


def _graph(contract: DSLContract) -> dict[str, list[str]]:
    graph: dict[str, list[str]] = {state: [] for state in contract.states}
    terminals = set(contract.terminals)
    arbiters = contract.arbiters
    for transition in contract.transitions:
        if transition.source not in terminals and transition.event != "TIMEOUT":
            if transition.event in ARBITRATION_EVENTS and transition.actor not in arbiters:
                continue
            graph[transition.source].append(transition.target)
    for timeout in contract.timeouts:
        if timeout.source not in terminals and timeout.days > 0:
            graph[timeout.source].append(timeout.target)
    return graph


def _reachable(graph: dict[str, list[str]], starts: list[str]) -> set[str]:
    visited = set(starts)
    queue = deque(starts)
    while queue:
        for target in graph[queue.popleft()]:
            if target not in visited:
                visited.add(target)
                queue.append(target)
    return visited


def check_completeness(contract: DSLContract) -> list[Finding]:
    findings: list[Finding] = []
    if contract.amount <= 0:
        findings.append(_finding("V001_NO_AMOUNT", Severity.CRITICAL, "сумма не задана"))
    if not contract.parties:
        findings.append(_finding("V001_NO_PARTIES", Severity.CRITICAL, "нет сторон сделки"))
    if not contract.initial.strip():
        findings.append(_finding("V001_NO_INITIAL", Severity.CRITICAL, "нет начального состояния"))
    if not contract.terminals:
        findings.append(
            _finding("V001_NO_TERMINAL", Severity.CRITICAL, "нет терминальных состояний")
        )
    if not contract.transitions:
        findings.append(
            _finding("V001_NO_TRANSITIONS", Severity.CRITICAL, "нет переходов")
        )
    return findings


def check_unambiguity(contract: DSLContract) -> list[Finding]:
    findings: list[Finding] = []
    keys: dict[tuple[str, str, str | None], int] = {}
    arbiters = contract.arbiters
    for transition in contract.transitions:
        if transition.event == "TIMEOUT":
            findings.append(
                _finding(
                    "V002_RESERVED_TIMEOUT_EVENT",
                    Severity.CRITICAL,
                    f"таймаут из {transition.source} задаётся командой timeout",
                )
            )
        if transition.source not in contract.terminals and (
            transition.event in ARBITRATION_EVENTS and transition.actor not in arbiters
        ):
            findings.append(
                _finding(
                    "V002_ARBITER_REQUIRED",
                    Severity.CRITICAL,
                    f"переход {transition.event} из {transition.source} требует актора с ролью arbiter",
                )
            )
        keys[transition.key] = keys.get(transition.key, 0) + 1
    for key, count in keys.items():
        if count > 1:
            findings.append(
                _finding(
                    "V002_DUPLICATE_TRANSITION",
                    Severity.CRITICAL,
                    f"неоднозначный переход {key}: вариантов — {count}",
                )
            )
    counts = Counter(timeout.source for timeout in contract.timeouts)
    for state, count in sorted(counts.items()):
        if count > 1:
            findings.append(
                _finding(
                    "V002_MULTIPLE_TIMEOUTS",
                    Severity.CRITICAL,
                    f"несколько таймаутов для состояния {state}",
                )
            )
    for timeout in contract.timeouts:
        if timeout.days <= 0:
            findings.append(
                _finding(
                    "V002_INVALID_TIMEOUT",
                    Severity.CRITICAL,
                    f"таймаут из {timeout.source} должен быть положительным",
                )
            )
    return findings


def check_no_deadlock(contract: DSLContract) -> list[Finding]:
    graph = _graph(contract)
    terminals = set(contract.terminals)
    reverse: dict[str, list[str]] = {state: [] for state in graph}
    for state, targets in graph.items():
        for target in targets:
            reverse[target].append(state)

    reachable = _reachable(graph, [contract.initial])
    can_finish = _reachable(reverse, contract.terminals)
    findings: list[Finding] = []
    for state in sorted(graph.keys() - terminals):
        if not graph[state]:
            message = f"состояние {state} не имеет выхода"
        elif state in reachable and state not in can_finish:
            message = f"из состояния {state} нельзя дойти до финала"
        else:
            continue
        findings.append(_finding("V003_DEADLOCK_STATE", Severity.CRITICAL, message))

    active = reachable - terminals
    dispute_states = {
        transition.target
        for transition in contract.transitions
        if transition.event == "DISPUTE" and transition.source in active
    }
    dispute_states.update(
        transition.source
        for transition in contract.transitions
        if transition.event in ARBITRATION_EVENTS
    )
    reverse_timeouts: dict[str, list[str]] = {state: [] for state in graph}
    counts = Counter(timeout.source for timeout in contract.timeouts)
    for timeout in contract.timeouts:
        if timeout.source not in terminals and timeout.days > 0 and counts[timeout.source] == 1:
            reverse_timeouts[timeout.target].append(timeout.source)
    can_finish_without_actor = _reachable(reverse_timeouts, contract.terminals)
    stalled_disputes = (dispute_states & reachable & can_finish) - can_finish_without_actor
    for state in sorted(stalled_disputes):
        findings.append(
            _finding(
                "V003_DISPUTE_NO_TIMEOUT_EXIT",
                Severity.CRITICAL,
                f"спор в состоянии {state} не завершится по таймауту без действий арбитра",
            )
        )
    return findings


def check_reachability(contract: DSLContract) -> list[Finding]:
    findings: list[Finding] = []
    visited = _reachable(_graph(contract), [contract.initial])
    for terminal in contract.terminals:
        if terminal not in visited:
            findings.append(
                _finding(
                    "V004_UNREACHABLE_TERMINAL",
                    Severity.CRITICAL,
                    f"терминальное состояние {terminal} недостижимо",
                )
            )
    return findings


def check_refund_path(contract: DSLContract) -> list[Finding]:
    refund_states = {
        terminal for terminal in contract.terminals if "REFUND" in terminal.upper()
    }
    if not refund_states:
        return [
            _finding(
                "V005_NO_REFUND_PATH",
                Severity.WARNING,
                "нет терминального состояния возврата средств",
            )
        ]
    reachable = _reachable(_graph(contract), [contract.initial])
    if not (reachable & refund_states):
        return [
            _finding(
                "V005_NO_REFUND_PATH",
                Severity.CRITICAL,
                "возврат средств описан, но недостижим из начального состояния",
            )
        ]
    return []


def _role_key(role: str) -> str:
    role = role.strip().casefold()
    return ROLE_ALIASES.get(role, role)


def _name_key(name: str) -> str:
    return " ".join(name.casefold().split())


def _check_spec_parties(contract: DSLContract, spec: DealSpec) -> list[Finding]:
    if not spec.parties:
        declared_roles = {_role_key(party.role) for party in contract.parties}
        if {"buyer", "seller"} <= declared_roles:
            return []
        return [
            _finding("V006_ROLE_MISMATCH", Severity.WARNING, "в DSL нет явных ролей buyer/seller")
        ]

    findings: list[Finding] = []
    unmatched = list(contract.parties)
    expected_roles = {_role_key(party.role) for party in spec.parties}
    for party in spec.parties:
        name = _name_key(party.name)
        role = _role_key(party.role)
        legacy_name = name == party.role.strip().casefold()
        matches = [
            decl
            for decl in unmatched
            if (not role or _role_key(decl.role) == role)
            and (name == _name_key(decl.label) or (legacy_name and name == _name_key(decl.name)))
        ]
        if len(matches) == 1:
            unmatched.remove(matches[0])
            continue
        findings.append(
            _finding(
                "V006_PARTY_MISMATCH",
                Severity.CRITICAL,
                f"для стороны {party.name!r} ({party.role or 'роль не задана'}) "
                f"в DSL найдено соответствий: {len(matches)}, ожидается одно",
            )
        )

    extra_parties = [
        decl.label
        for decl in unmatched
        if _role_key(decl.role) != "arbiter" or "arbiter" in expected_roles
    ]
    if extra_parties:
        findings.append(
            _finding(
                "V006_PARTY_MISMATCH",
                Severity.CRITICAL,
                f"в DSL добавлены стороны, которых нет в DealSpec: {', '.join(extra_parties)}",
            )
        )
    return findings


def _check_spec_deadline(contract: DSLContract, expected: int) -> list[Finding]:
    active_states = _reachable(_graph(contract), [contract.initial]) - set(contract.terminals)
    deadline_states = {
        transition.target
        for transition in contract.transitions
        if transition.source in active_states and transition.event == "FUND"
    }
    timeouts = [timeout for timeout in contract.timeouts if timeout.source in active_states]
    if not deadline_states:
        if len(timeouts) > 1:
            return [
                _finding(
                    "V006_DEADLINE_AMBIGUOUS",
                    Severity.CRITICAL,
                    "без перехода FUND нельзя выделить таймаут сделки среди нескольких таймаутов",
                )
            ]
        if not timeouts:
            return [
                _finding(
                    "V006_DEADLINE_MISSING",
                    Severity.CRITICAL,
                    f"в DSL нет достижимого таймаута для срока {expected} дн. из DealSpec",
                )
            ]
        deadline_states = {timeouts[0].source}

    findings: list[Finding] = []
    for state in sorted(deadline_states):
        days = {timeout.days for timeout in timeouts if timeout.source == state}
        if not days:
            findings.append(
                _finding(
                    "V006_DEADLINE_MISSING",
                    Severity.CRITICAL,
                    f"из состояния {state} нет таймаута для срока {expected} дн. из DealSpec",
                )
            )
        elif days != {expected}:
            actual = ", ".join(str(value) for value in sorted(days))
            findings.append(
                _finding(
                    "V006_DEADLINE_MISMATCH",
                    Severity.CRITICAL,
                    f"таймаут из {state} ({actual} дн.) не совпадает с DealSpec ({expected} дн.)",
                )
            )
    return findings


def check_spec_match(contract: DSLContract, spec: DealSpec | None) -> list[Finding]:
    if spec is None:
        return []
    findings: list[Finding] = []
    if spec.amount is not None and contract.amount != spec.amount:
        findings.append(
            _finding(
                "V006_AMOUNT_MISMATCH",
                Severity.CRITICAL,
                f"сумма в DSL ({contract.amount}) не совпадает с DealSpec ({spec.amount})",
            )
        )
    if spec.currency != contract.currency:
        findings.append(
            _finding(
                "V006_CURRENCY_MISMATCH",
                Severity.CRITICAL,
                f"валюта в DSL ({contract.currency}) не совпадает с DealSpec ({spec.currency})",
            )
        )
    findings.extend(_check_spec_parties(contract, spec))
    if spec.deadline_days is not None:
        findings.extend(_check_spec_deadline(contract, spec.deadline_days))
    return findings


def check_all(contract: Contract, spec: DealSpec | None = None) -> list[Finding]:
    """Запускает все проверки. `contract.ast` ожидает DSLContract."""
    dsl = contract.ast
    if not isinstance(dsl, DSLContract):
        return [
            _finding(
                "V000_NO_AST",
                Severity.CRITICAL,
                "у контракта нет разобранного AST — проверка невозможна",
            )
        ]
    findings = check_completeness(dsl)
    findings.extend(check_unambiguity(dsl))
    findings.extend(check_no_deadlock(dsl))
    findings.extend(check_reachability(dsl))
    findings.extend(check_refund_path(dsl))
    findings.extend(check_spec_match(dsl, spec))
    return findings
