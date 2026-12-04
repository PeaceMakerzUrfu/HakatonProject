"""Проверки V001–V006. Никакого LLM, только граф переходов."""

from __future__ import annotations

from collections import deque
from typing import TYPE_CHECKING

from drc.dsl.ast import DSLContract
from drc.models import DealSpec, Finding, Severity

if TYPE_CHECKING:
    from drc.models import Contract


def _finding(code: str, severity: Severity, message: str) -> Finding:
    return Finding(code=code, severity=severity, message=message, source="verifier")


def _graph(contract: DSLContract) -> dict[str, list[str]]:
    graph: dict[str, list[str]] = {state: [] for state in contract.states}
    terminals = set(contract.terminals)
    for transition in contract.transitions:
        if transition.source not in terminals and transition.event != "TIMEOUT":
            graph[transition.source].append(transition.target)
    for timeout in contract.timeouts:
        if timeout.source not in terminals:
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
    for transition in contract.transitions:
        if transition.event == "TIMEOUT":
            findings.append(
                _finding(
                    "V002_RESERVED_TIMEOUT_EVENT",
                    Severity.CRITICAL,
                    f"таймаут из {transition.source} задаётся командой timeout",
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
    for state in sorted(contract.states):
        timeouts = [timeout for timeout in contract.timeouts if timeout.source == state]
        if len(timeouts) > 1:
            findings.append(
                _finding(
                    "V002_MULTIPLE_TIMEOUTS",
                    Severity.CRITICAL,
                    f"несколько таймаутов для состояния {state}",
                )
            )
    return findings


def check_no_deadlock(contract: DSLContract) -> list[Finding]:
    graph = _graph(contract)
    reverse: dict[str, list[str]] = {state: [] for state in graph}
    for state, targets in graph.items():
        for target in targets:
            reverse[target].append(state)

    reachable = _reachable(graph, [contract.initial])
    can_finish = _reachable(reverse, contract.terminals)
    findings: list[Finding] = []
    for state in sorted(graph.keys() - set(contract.terminals)):
        if not graph[state]:
            message = f"состояние {state} не имеет выхода"
        elif state in reachable and state not in can_finish:
            message = f"из состояния {state} нельзя дойти до финала"
        else:
            continue
        findings.append(_finding("V003_DEADLOCK_STATE", Severity.CRITICAL, message))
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
    declared = {party.role for party in contract.parties}
    if "buyer" not in declared or "seller" not in declared:
        findings.append(
            _finding(
                "V006_ROLE_MISMATCH",
                Severity.WARNING,
                "в DSL нет явных ролей buyer/seller",
            )
        )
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
