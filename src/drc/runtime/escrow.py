"""Детерминированная машина состояний и генератор сценариев."""

from __future__ import annotations

from collections import deque

from drc.dsl.ast import DSLContract, Timeout, Transition
from drc.models import SimulationResult

MAX_STEPS = 20


class TransitionError(RuntimeError):
    pass


class EscrowMachine:
    def __init__(self, contract: DSLContract) -> None:
        self.contract = contract
        self.state = contract.initial
        self.trace: list[str] = []

    @property
    def is_terminal(self) -> bool:
        return self.state in self.contract.terminals

    def is_deadlocked(self) -> bool:
        if self.is_terminal:
            return False
        return not any(
            t.source == self.state for t in self.contract.transitions
        ) and not any(timeout.source == self.state for timeout in self.contract.timeouts)

    def step(self, event: str, actor: str | None = None) -> str:
        if self.is_terminal:
            raise TransitionError(f"контракт уже завершён в состоянии {self.state}")
        for transition in self.contract.transitions:
            if (
                transition.event == event
                and transition.source == self.state
                and transition.actor == actor
            ):
                self._apply(f"{event}({actor or '-'})", transition)
                return self.state
        if event == "TIMEOUT":
            timeout = next(
                (t for t in self.contract.timeouts if t.source == self.state), None
            )
            if timeout:
                self._apply(f"TIMEOUT({timeout.days}d)", timeout)
                return self.state
        raise TransitionError(
            f"нет перехода {event}({actor or '-'}) из состояния {self.state}"
        )

    def _apply(self, label: str, edge: Transition | Timeout) -> None:
        previous = self.state
        self.state = edge.target
        self.trace.append(f"{previous} --{label}--> {self.state}")


def find_path(contract: DSLContract, target: str) -> list[tuple[str, str | None]] | None:
    """Кратчайший путь до состояния `target` как список (event, actor)."""
    queue: deque[tuple[str, list[tuple[str, str | None]]]] = deque(
        [(contract.initial, [])]
    )
    visited = {contract.initial}
    while queue:
        state, path = queue.popleft()
        if state == target:
            return path
        if len(path) >= MAX_STEPS:
            continue
        options = [(t.event, t.actor, t.target) for t in contract.transitions if t.source == state]
        options.extend(
            ("TIMEOUT", None, timeout.target)
            for timeout in contract.timeouts
            if timeout.source == state
        )
        for event, actor, target_state in options:
            if target_state in visited:
                continue
            visited.add(target_state)
            queue.append((target_state, [*path, (event, actor)]))
    return None


def simulate(
    contract: DSLContract, events: list[tuple[str, str | None]]
) -> SimulationResult:
    """Прогоняет последовательность событий в песочнице."""
    machine = EscrowMachine(contract)
    try:
        for event, actor in events:
            machine.step(event, actor)
        return SimulationResult(
            ok=machine.is_terminal,
            final_state=machine.state,
            trace=machine.trace,
            error=None if machine.is_terminal else "контракт не завершён",
        )
    except TransitionError as exc:
        return SimulationResult(
            ok=False,
            final_state=machine.state,
            trace=machine.trace,
            error=str(exc),
        )
