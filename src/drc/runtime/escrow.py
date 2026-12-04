"""Детерминированная машина состояний и генератор сценариев."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from drc.dsl.ast import DSLContract, Timeout, Transition
from drc.models import SimulationResult

MAX_STEPS = 20
SCENARIO_EVENTS = {"CANCEL", "DISPUTE", "RESOLVE_PAY", "RESOLVE_REFUND", "TIMEOUT"}
Event = tuple[str, str | None]


@dataclass(frozen=True)
class Scenario:
    name: str
    events: list[Event] | None
    expected_terminal: str | None = None


class TransitionError(RuntimeError):
    pass


def _moves(contract: DSLContract, state: str) -> dict[Event, Transition | Timeout | None]:
    if state in contract.terminals:
        return {}

    moves: dict[Event, Transition | Timeout | None] = {}
    for transition in contract.transitions:
        if transition.source == state and transition.event != "TIMEOUT":
            key = (transition.event, transition.actor)
            moves[key] = None if key in moves else transition

    for timeout in contract.timeouts:
        if timeout.source == state:
            key = ("TIMEOUT", None)
            moves[key] = None if key in moves else timeout
    return moves


class EscrowMachine:
    def __init__(self, contract: DSLContract) -> None:
        self.contract = contract
        self.state = contract.initial
        self.trace: list[str] = []

    @property
    def is_terminal(self) -> bool:
        return self.state in self.contract.terminals

    def is_deadlocked(self) -> bool:
        return not self.is_terminal and not _moves(self.contract, self.state)

    def step(self, event: str, actor: str | None = None) -> str:
        if self.is_terminal:
            raise TransitionError(f"контракт уже завершён в состоянии {self.state}")
        if len(self.trace) >= MAX_STEPS:
            raise TransitionError(f"превышен лимит исполнения: {MAX_STEPS} шагов")

        label = f"{event}({actor or '-'})"
        key = (event, actor)
        moves = _moves(self.contract, self.state)
        if key not in moves:
            raise TransitionError(f"нет перехода {label} из состояния {self.state}")
        edge = moves[key]
        if edge is None:
            raise TransitionError(f"неоднозначный переход {label} из состояния {self.state}")
        if isinstance(edge, Timeout):
            label = f"TIMEOUT({edge.days}d)"

        previous = self.state
        self.state = edge.target
        self.trace.append(f"{previous} --{label}--> {self.state}")
        return self.state


def _paths_from(contract: DSLContract, start: str) -> dict[str, list[Event]]:
    paths: dict[str, list[Event]] = {start: []}
    queue = deque([start])
    while queue:
        state = queue.popleft()
        path = paths[state]
        if len(path) >= MAX_STEPS:
            continue
        for event, edge in _moves(contract, state).items():
            if edge is None or edge.target in paths:
                continue
            paths[edge.target] = [*path, event]
            queue.append(edge.target)
    return paths


def find_path(contract: DSLContract, target: str) -> list[Event] | None:
    """Кратчайший исполнимый путь из начального состояния в пределах лимита."""
    return _paths_from(contract, contract.initial).get(target)


def build_scenarios(contract: DSLContract) -> list[Scenario]:
    """Планирует прогоны до финалов и через особые события сделки."""
    paths = _paths_from(contract, contract.initial)
    scenarios = [Scenario(state, paths.get(state), state) for state in contract.terminals]
    terminals = set(contract.terminals)

    for state, prefix in paths.items():
        for event, edge in _moves(contract, state).items():
            event_name, actor = event
            if event_name not in SCENARIO_EVENTS or edge is None:
                continue

            endings = _paths_from(contract, edge.target)
            terminal = next((state for state in endings if state in terminals), None)
            suffix = endings[terminal] if terminal is not None else []
            name = f"{event_name}@{state}"
            if actor is not None:
                name += f"({actor})"
            scenarios.append(Scenario(name, [*prefix, event, *suffix], terminal))
    return scenarios


def simulate(contract: DSLContract, events: list[Event]) -> SimulationResult:
    """Прогоняет последовательность событий в песочнице."""
    machine = EscrowMachine(contract)
    try:
        for event, actor in events:
            machine.step(event, actor)
        error = None
        if machine.is_deadlocked():
            error = f"состояние {machine.state} не имеет выхода"
        elif not machine.is_terminal:
            error = f"контракт не завершён в состоянии {machine.state}"
        return SimulationResult(
            ok=machine.is_terminal,
            final_state=machine.state,
            trace=machine.trace,
            error=error,
        )
    except TransitionError as exc:
        return SimulationResult(
            ok=False,
            final_state=machine.state,
            trace=machine.trace,
            error=str(exc),
        )
