"""Строгий fail-closed парсер DSL."""

from __future__ import annotations

import re

from drc.dsl.ast import DSLContract, PartyDecl, Timeout, Transition

IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
STATE = r"[A-Z_][A-Z0-9_]*"
MAX_STATES = 32
MAX_TRANSITIONS = 64
MAX_TIMEOUTS = 8

PATTERNS = {
    "deal": re.compile(r'deal\s+"(?P<value>[^"]+)"\s*;?$'),
    "amount": re.compile(r"amount\s+(?P<value>\S+)\s+(?P<currency>[^\s;]+)\s*;?$"),
    "party": re.compile(
        rf'party\s+(?P<name>{IDENT})\s+"(?P<label>[^"]+)"\s+as\s+(?P<role>{IDENT})\s*;?$'
    ),
    "initial": re.compile(rf"initial\s+(?P<value>{STATE})\s*;?$"),
    "transition": re.compile(
        rf"on\s+(?P<event>{STATE})\s+from\s+(?P<actor>{IDENT})\s*:\s*"
        rf"(?P<source>{STATE})\s*->\s*(?P<target>{STATE})\s*;?$"
    ),
    "timeout": re.compile(
        rf"timeout\s+(?P<days>\S+?)d\s+from\s+(?P<source>{STATE})\s*->\s*"
        rf"(?P<target>{STATE})\s*;?$"
    ),
    "terminal": re.compile(rf"terminal\s+(?P<states>{STATE}(?:\s+{STATE})*)\s*;?$"),
}
ORDER = {kind: index for index, kind in enumerate(PATTERNS)}
REQUIRED = ("deal", "amount", "party", "initial", "transition", "terminal")
SINGLE = {"deal", "amount", "initial", "terminal"}


class DSLError(ValueError):
    def __init__(self, line: int, message: str, code: str = "E_PARSE_LINE") -> None:
        self.line = line
        self.message = message
        self.code = code
        super().__init__(f"line {line}: {message}")


def _strip_comment(raw: str) -> str:
    quoted = False
    for index, char in enumerate(raw):
        if char == '"':
            quoted = not quoted
        elif char == "#" and not quoted:
            return raw[:index].strip()
    return raw.strip()


def _match(line: str) -> tuple[str, re.Match[str]] | None:
    for kind, pattern in PATTERNS.items():
        found = pattern.fullmatch(line)
        if found:
            return kind, found
    return None


def _positive(value: str, line: int, code: str) -> int:
    if not re.fullmatch(r"[0-9]+", value):
        raise DSLError(line, "ожидается положительное целое число", code)
    try:
        result = int(value)
    except ValueError as exc:
        raise DSLError(line, "слишком большое число", code) from exc
    if result <= 0:
        raise DSLError(line, "число должно быть больше нуля", code)
    return result


def parse_dsl(source: str) -> DSLContract:
    """Возвращает полный AST либо выбрасывает DSLError при первой ошибке."""
    title = initial = ""
    amount = 0
    parties: list[PartyDecl] = []
    transitions: list[Transition] = []
    timeouts: list[Timeout] = []
    terminals: list[str] = []
    seen: set[str] = set()
    actors = {"system"}
    keys: set[tuple[str, str, str | None]] = set()
    timeout_sources: set[str] = set()
    states: set[str] = set()
    previous = -1

    for number, raw in enumerate(source.splitlines(), start=1):
        line = _strip_comment(raw)
        if not line:
            continue
        parsed = _match(line)
        if parsed is None:
            raise DSLError(number, f"некорректная строка: {line!r}")
        kind, found = parsed
        g = found.groupdict()
        if kind in SINGLE and kind in seen:
            raise DSLError(number, f"повторная секция {kind}", "E_DUPLICATE_SECTION")
        if ORDER[kind] < previous:
            raise DSLError(number, f"нарушен порядок секций: {kind}", "E_INVALID_ORDER")
        previous = ORDER[kind]
        seen.add(kind)

        if kind == "deal":
            title = g["value"]
        elif kind == "amount":
            amount = _positive(g["value"], number, "E_INVALID_AMOUNT")
            if g["currency"] != "RUB":
                raise DSLError(number, "разрешена только RUB", "E_INVALID_CURRENCY")
        elif kind == "party":
            name = g["name"]
            if name in actors:
                raise DSLError(number, f"повторный или зарезервированный актор: {name}",
                               "E_DUPLICATE_PARTY")
            actors.add(name)
            parties.append(PartyDecl(name, g["label"], g["role"]))
        elif kind == "initial":
            initial = g["value"]
            states.add(initial)
        elif kind == "transition":
            if g["event"] == "TIMEOUT":
                raise DSLError(number, "TIMEOUT задаётся командой timeout", "E_PARSE_LINE")
            if g["actor"] not in actors:
                raise DSLError(number, f"неизвестный актор: {g['actor']}", "E_UNKNOWN_ACTOR")
            edge = Transition(g["event"], g["source"], g["target"], g["actor"])
            if edge.key in keys:
                raise DSLError(number, f"дублирующий переход: {edge.key}",
                               "E_DUPLICATE_TRANSITION")
            keys.add(edge.key)
            transitions.append(edge)
            states.update((edge.source, edge.target))
        elif kind == "timeout":
            days = _positive(g["days"], number, "E_INVALID_TIMEOUT")
            if g["source"] in timeout_sources:
                raise DSLError(number, "несколько таймаутов одного состояния",
                               "E_DUPLICATE_TIMEOUT")
            timeout_sources.add(g["source"])
            timeouts.append(Timeout(days, g["source"], g["target"]))
            states.update((g["source"], g["target"]))
        elif kind == "terminal":
            terminals = g["states"].split()
            if len(set(terminals)) != len(terminals):
                raise DSLError(number, "повторное конечное состояние", "E_DUPLICATE_TERMINAL")
            states.update(terminals)

        if (len(states) > MAX_STATES or len(transitions) > MAX_TRANSITIONS
                or len(timeouts) > MAX_TIMEOUTS):
            raise DSLError(number, "превышен лимит размера контракта", "E_LIMIT_EXCEEDED")

    for kind in REQUIRED:
        if kind not in seen:
            raise DSLError(0, f"отсутствует секция {kind}", "E_MISSING_SECTION")
    return DSLContract(title, amount, "RUB", parties, initial, transitions, timeouts, terminals)
