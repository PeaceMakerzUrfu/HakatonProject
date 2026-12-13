"""Детерминированная машина состояний и генератор сценариев."""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass

from drc.dsl.ast import ARBITRATION_EVENTS, DSLContract, Timeout, Transition
from drc.models import SimulationResult

MAX_STEPS = 20
SCENARIO_EVENTS = {"CANCEL", "DISPUTE", "TIMEOUT"} | ARBITRATION_EVENTS
Event = tuple[str, str | None]


@dataclass(frozen=True)
class TimedEvent:
    day: int
    event: str
    actor: str | None = None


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
    arbiters = contract.arbiters
    for transition in contract.transitions:
        if transition.source == state and transition.event != "TIMEOUT":
            if transition.event in ARBITRATION_EVENTS and transition.actor not in arbiters:
                continue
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
        self.day = 0
        self._entered_at = 0

    @property
    def is_terminal(self) -> bool:
        return self.state in self.contract.terminals

    @property
    def available_actions(self) -> list[Transition]:
        """Ручные действия с учётом ролей, неоднозначности и терминалов."""
        return [
            edge for edge in _moves(self.contract, self.state).values()
            if isinstance(edge, Transition)
        ]

    @property
    def next_deadline(self) -> int | None:
        edge = _moves(self.contract, self.state).get(("TIMEOUT", None))
        return self._deadline(edge) if isinstance(edge, Timeout) else None

    def is_deadlocked(self) -> bool:
        return not self.is_terminal and not _moves(self.contract, self.state)

    def advance_to(self, day: int) -> str:
        """Продвигает время и исполняет все наступившие таймауты по порядку."""
        if type(day) is not int or day < self.day:
            raise TransitionError(f"день должен быть целым числом не раньше дня {self.day}")
        while not self.is_terminal:
            moves = _moves(self.contract, self.state)
            key = ("TIMEOUT", None)
            if key not in moves:
                break
            edge = moves[key]
            if not isinstance(edge, Timeout):
                raise TransitionError(f"неоднозначный таймаут из состояния {self.state}")
            due_day = self._deadline(edge)
            if due_day > day:
                break
            self._apply(edge, f"TIMEOUT({edge.days}d)", due_day)
        self.day = day
        return self.state

    def step(self, event: str, actor: str | None = None) -> str:
        if self.is_terminal:
            raise TransitionError(f"контракт уже завершён в состоянии {self.state}")
        if event in ARBITRATION_EVENTS and actor not in self.contract.arbiters:
            raise TransitionError(f"событие {event} доступно только арбитру")

        label = f"{event}({actor or '-'})"
        key = (event, actor)
        moves = _moves(self.contract, self.state)
        if key not in moves:
            raise TransitionError(f"нет перехода {label} из состояния {self.state}")
        edge = moves[key]
        if edge is None:
            raise TransitionError(f"неоднозначный переход {label} из состояния {self.state}")
        if isinstance(edge, Timeout):
            return self._apply(edge, f"TIMEOUT({edge.days}d)", self._deadline(edge))
        return self._apply(edge, label, self.day)

    def _deadline(self, timeout: Timeout) -> int:
        if timeout.days <= 0:
            raise TransitionError(f"таймаут из состояния {self.state} должен быть положительным")
        return self._entered_at + timeout.days

    def _apply(self, edge: Transition | Timeout, label: str, day: int) -> str:
        if len(self.trace) >= MAX_STEPS:
            raise TransitionError(f"превышен лимит исполнения: {MAX_STEPS} шагов")
        previous = self.state
        self.state = edge.target
        self.day = day
        if isinstance(edge, Timeout) or self.state != previous:
            self._entered_at = day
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


def simulate(
    contract: DSLContract,
    events: Sequence[Event | TimedEvent],
    *,
    until_day: int | None = None,
) -> SimulationResult:
    """Прогоняет последовательность событий в песочнице."""
    machine = EscrowMachine(contract)
    try:
        for event in events:
            if isinstance(event, TimedEvent):
                if event.event == "TIMEOUT" and event.actor is None:
                    raise TransitionError("таймаут срабатывает при продвижении времени")
                machine.advance_to(event.day)
                machine.step(event.event, event.actor)
            else:
                machine.step(*event)
        if until_day is not None:
            machine.advance_to(until_day)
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
