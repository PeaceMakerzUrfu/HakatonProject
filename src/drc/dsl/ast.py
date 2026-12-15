"""AST DSL-контракта: только данные, без исполнения."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


ARBITRATION_EVENTS = frozenset({"RESOLVE_PAY", "RESOLVE_REFUND"})


@dataclass(frozen=True)
class PartyDecl:
    name: str
    label: str
    role: str


@dataclass(frozen=True)
class Transition:
    event: str
    source: str
    target: str
    actor: str | None = None

    @property
    def key(self) -> tuple[str, str, str | None]:
        return (self.event, self.source, self.actor)


@dataclass(frozen=True)
class Timeout:
    days: int
    source: str
    target: str


@dataclass
class DSLContract:
    title: str
    amount: int
    currency: str
    parties: list[PartyDecl] = field(default_factory=list)
    initial: str = "CREATED"
    transitions: list[Transition] = field(default_factory=list)
    timeouts: list[Timeout] = field(default_factory=list)
    terminals: list[str] = field(default_factory=list)

    @property
    def states(self) -> set[str]:
        states = {self.initial, *self.terminals}
        for transition in self.transitions:
            states.update((transition.source, transition.target))
        for timeout in self.timeouts:
            states.update((timeout.source, timeout.target))
        return states

    @property
    def actors(self) -> set[str]:
        return {party.name for party in self.parties} | {"system"}

    @property
    def arbiters(self) -> set[str]:
        return {
            party.name
            for party in self.parties
            if party.role.casefold() == "arbiter" and party.name != "system"
        }

    def to_dict(self) -> dict:
        return asdict(self)
