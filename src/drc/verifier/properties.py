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


def _neighbours(contract: DSLContract, state: str) -> list[str]:
    targets = [t.target for t in contract.transitions if t.source == state]
    targets.extend(timeout.target for timeout in contract.timeouts if timeout.source == state)
    return targets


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
    for state in contract.states:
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
    findings: list[Finding] = []
    for state in sorted(contract.states - set(contract.terminals)):
        if not _neighbours(contract, state):
            findings.append(
                _finding(
                    "V003_DEADLOCK_STATE",
                    Severity.CRITICAL,
                    f"состояние {state} не имеет выхода — деньги могут зависнуть",
                )
            )
    return findings


def check_reachability(contract: DSLContract) -> list[Finding]:
    findings: list[Finding] = []
    visited = {contract.initial}
    queue = deque([contract.initial])
    while queue:
        current = queue.popleft()
        for nxt in _neighbours(contract, current):
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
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
    reachable = {contract.initial}
    queue = deque([contract.initial])
    while queue:
        current = queue.popleft()
        for nxt in _neighbours(contract, current):
            if nxt not in reachable:
                reachable.add(nxt)
                queue.append(nxt)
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
