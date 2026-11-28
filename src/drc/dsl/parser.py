"""Fail-closed парсер DSL. Любая неизвестная строка — ошибка с номером строки."""

from __future__ import annotations

import re
from typing import Any

from drc.dsl.ast import DSLContract, PartyDecl, Timeout, Transition

IDENT = r"[A-Za-z_][A-Za-z0-9_]*"

PATTERNS: dict[str, re.Pattern[str]] = {
    "deal": re.compile(r'deal\s+"(?P<value>[^"]+)"\s*;?$'),
    "amount": re.compile(r"amount\s+(?P<value>\d+)\s+(?P<currency>[A-Z]{3})\s*;?$"),
    "party": re.compile(
        rf'party\s+(?P<name>{IDENT})\s+"(?P<label>[^"]+)"\s+as\s+(?P<role>{IDENT})\s*;?$'
    ),
    "initial": re.compile(rf"initial\s+(?P<value>{IDENT})\s*;?$"),
    "transition": re.compile(
        rf"on\s+(?P<event>{IDENT})(?:\s+from\s+(?P<actor>{IDENT}))?\s*:\s*"
        rf"(?P<source>{IDENT})\s*->\s*(?P<target>{IDENT})\s*;?$"
    ),
    "timeout": re.compile(
        rf"timeout\s+(?P<days>\d+)d\s+from\s+(?P<source>{IDENT})\s*->\s*"
        rf"(?P<target>{IDENT})\s*;?$"
    ),
    "terminal": re.compile(rf"terminal\s+(?P<states>{IDENT}(?:\s+{IDENT})*)\s*;?$"),
}


class DSLError(ValueError):
    def __init__(self, line: int, message: str) -> None:
        self.line = line
        self.message = message
        super().__init__(f"line {line}: {message}")

    @property
    def code(self) -> str:
        return "E_PARSE_LINE"


def _match(line: str) -> tuple[str, re.Match[str]] | None:
    for kind, pattern in PATTERNS.items():
        found = pattern.fullmatch(line)
        if found:
            return kind, found
    return None


def parse_dsl(source: str) -> DSLContract:
    """Разбирает DSL из строки. Бросает DSLError при первой же проблеме."""
    title = ""
    amount = 0
    currency = "RUB"
    parties: list[PartyDecl] = []
    initial = ""
    transitions: list[Transition] = []
    timeouts: list[Timeout] = []
    terminals: list[str] = []
    seen_transitions: set[tuple[str, str, str | None]] = set()
    seen_parties: set[str] = set()

    for number, raw in enumerate(source.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parsed = _match(line)
        if parsed is None:
            raise DSLError(number, f"неизвестная или некорректная строка: {line!r}")
        kind, found = parsed
        groups: dict[str, Any] = found.groupdict()

        if kind == "deal":
            title = groups["value"]
        elif kind == "amount":
            amount = int(groups["value"])
            currency = groups["currency"]
        elif kind == "party":
            name = groups["name"]
            if name in seen_parties:
                raise DSLError(number, f"повторное имя актора: {name}")
            seen_parties.add(name)
            parties.append(PartyDecl(name, groups["label"], groups["role"]))
        elif kind == "initial":
            initial = groups["value"]
        elif kind == "transition":
            transition = Transition(
                event=groups["event"],
                source=groups["source"],
                target=groups["target"],
                actor=groups["actor"],
            )
            if transition.key in seen_transitions:
                raise DSLError(number, f"дублирующий переход: {transition.key}")
            seen_transitions.add(transition.key)
            transitions.append(transition)
        elif kind == "timeout":
            timeouts.append(
                Timeout(int(groups["days"]), groups["source"], groups["target"])
            )
        elif kind == "terminal":
            terminals = groups["states"].split()

    if not title:
        raise DSLError(0, "отсутствует секция deal")
    if amount <= 0:
        raise DSLError(0, "сумма должна быть положительной")
    if not parties:
        raise DSLError(0, "не указана ни одна сторона")
    if not initial:
        raise DSLError(0, "отсутствует секция initial")
    if not terminals:
        raise DSLError(0, "отсутствует секция terminal")

    contract = DSLContract(
        title=title,
        amount=amount,
        currency=currency,
        parties=parties,
        initial=initial,
        transitions=transitions,
        timeouts=timeouts,
        terminals=terminals,
    )
    known_states = contract.states
    for transition in transitions:
        if transition.actor and transition.actor not in contract.actors:
            raise DSLError(0, f"неизвестный актор: {transition.actor}")
    for timeout in timeouts:
        if timeout.source not in known_states or timeout.target not in known_states:
            raise DSLError(0, f"таймаут ссылается на неизвестное состояние: {timeout}")
    return contract
