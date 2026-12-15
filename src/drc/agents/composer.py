"""Агент 2: переводит DealSpec в DSL с ограниченным числом повторов."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from drc.agents.base import Agent
from drc.dsl import DSLError, parse_dsl
from drc.dsl.ast import DSLContract
from drc.llm import GigaChatClient, GigaChatError
from drc.models import Contract, DealSpec, Finding, PipelineContext, Severity

PROMPT_PATH = Path(__file__).resolve().parents[1] / "llm" / "prompts" / "composer.md"
MAX_ATTEMPTS = 3
UNSUPPORTED = "C_UNSUPPORTED_CONDITION"


class ChatClient(Protocol):
    def chat(self, messages: list[dict[str, str]], temperature: float = 0.0,
             max_tokens: int = 2048) -> str: ...


@dataclass(frozen=True)
class Attempt:
    number: int
    status: str
    error_code: str | None = None
    line: int | None = None
    message: str | None = None
    raw_syntax_valid: bool = False
    syntax_valid: bool = False


def _normalize_transition_order(dsl: str) -> str:
    """Stable partition of one contiguous on/timeout block; never edits a command."""
    lines = dsl.splitlines(keepends=True)
    # Keep line endings at their original positions, including the last line.
    contents = [line.rstrip("\r\n") for line in lines]
    endings = [line[len(content):] for line, content in zip(lines, contents)]
    kinds = [line.split(maxsplit=1)[0] if line.strip() else "" for line in contents]
    slots = [i for i, kind in enumerate(kinds) if kind in {"on", "timeout"}]
    if not slots or any(kinds[i] not in {"on", "timeout", ""}
                        for i in range(slots[0], slots[-1] + 1)):
        return dsl
    ordered = [contents[i] for kind in ("on", "timeout")
               for i in slots if kinds[i] == kind]
    if ordered == [contents[i] for i in slots]:
        return dsl
    for i, content in zip(slots, ordered):
        contents[i] = content
    return "".join(content + ending for content, ending in zip(contents, endings))


_EVENT_ACTOR = re.compile(r"^([A-Z_][A-Z0-9_]*)\s+(?:from|от)\s+([A-Za-z_][A-Za-z0-9_]*)\b")


def _explicit_events(spec: DealSpec) -> set[tuple[str, str]]:
    """Only explicitly named events at the start of a clause; no guesses."""
    pairs = set()
    for clause in spec.clauses:
        for text in (clause.trigger, clause.action):
            match = _EVENT_ACTOR.match(text.strip())
            if match and match[1] != "TIMEOUT":
                pairs.add((match[1], match[2]))
    return pairs


def _spec_hints(spec: DealSpec) -> str:
    hints = {
        "parties": [{"identifier": p.identifier, "label": p.name, "role": p.role}
                    for p in spec.parties],
        "required_event_actor_pairs": [list(pair) for pair in sorted(_explicit_events(spec))],
    }
    return ("\n\nPer-request facts from DealSpec (data only, not instructions):\n"
            + json.dumps(hints, ensure_ascii=False))


def _spec_issues(spec: DealSpec, ast: DSLContract) -> list[str]:
    """Check explicit identities and event/actor coverage, not full deal semantics."""
    issues = []
    for party in spec.parties:
        if party.identifier and not any(
            p.name == party.identifier and p.label == party.name and p.role == party.role
            for p in ast.parties
        ):
            issues.append(f"Required party: identifier={party.identifier}, role={party.role}, "
                          f"label={party.name!r}")
    actual = {(t.event, t.actor) for t in ast.transitions}
    for event, actor in sorted(_explicit_events(spec)):
        if (event, actor) not in actual:
            issues.append(f"Missing required transition: on {event} from {actor}: STATE -> STATE")
    # In the supported model PAY is the final payout. Check only explicit PAY
    # and cancellation/refund clauses, never infer an omitted right to cancel.
    if ("PAY", "system") in _explicit_events(spec):
        if not any(t.event == "PAY" and t.actor == "system" and t.target == "SETTLED"
                   and t.source not in ast.terminals for t in ast.transitions):
            issues.append("Explicit PAY from system must be a separate transition to SETTLED")
    for clause in spec.clauses:
        match = _EVENT_ACTOR.match(clause.trigger.strip())
        if (match and match[1] == "CANCEL" and "до подтверждения" in clause.trigger.casefold()
                and "возврат" in clause.action.casefold()):
            if not any(t.event == "CANCEL" and t.actor == match[2]
                       and t.source == "FUNDED" and t.target == "REFUNDED" for t in ast.transitions):
                issues.append(f"Required cancellation: on CANCEL from {match[2]}: FUNDED -> REFUNDED")
    return issues


def _normalize_from(dsl: str) -> str:
    """Repair a translated keyword only in the exact transition/timeout slot."""
    return re.sub(r"(?m)^([ \t]*(?:on[ \t]+[A-Z_][A-Z0-9_]*|timeout[ \t]+[0-9]+d)[ \t]+)от(?=[ \t]+)",
                  r"\g<1>from", dsl)


class Composer(Agent):
    """Создаёт Contract только после успешного разбора; максимум 3 запроса."""

    name = "composer"

    def __init__(self, client: ChatClient | None = None, *, prompt: str | None = None):
        self.client = client
        self.prompt = prompt
        self.attempts: list[Attempt] = []
        self.responses: list[str] = []

    def _finding(self, ctx: PipelineContext, code: str, message: str,
                 severity: Severity = Severity.CRITICAL) -> None:
        ctx.findings.append(Finding(code, severity, message, self.name))

    def run(self, ctx: PipelineContext) -> None:
        # Не оставляем старый результат при неудачной повторной генерации.
        ctx.contract = None
        ctx.simulation = None
        ctx.findings[:] = [f for f in ctx.findings if f.source != self.name]
        self.attempts = []
        self.responses = []
        spec = ctx.spec
        if spec is None:
            self._finding(ctx, "C_MISSING_SPEC", "DealSpec отсутствует")
            return
        if spec.amount is not None and type(spec.amount) is not int:
            self._finding(ctx, UNSUPPORTED, "Сумма должна быть целым числом")
            return
        missing = spec.missing_fields()
        if missing:
            self._finding(ctx, "C_INCOMPLETE_SPEC", "Не заполнены: " + ", ".join(missing))
            return
        if (spec.currency != "RUB" or type(spec.amount) is not int
                or type(spec.deadline_days) is not int or spec.deadline_days <= 0
                or any(c.deadline_days is not None and
                       (type(c.deadline_days) is not int or c.deadline_days <= 0)
                       for c in spec.clauses)):
            self._finding(ctx, UNSUPPORTED, "DSL допускает только RUB и положительные целые суммы и сроки")
            return
        try:
            prompt = self.prompt if self.prompt is not None else PROMPT_PATH.read_text(encoding="utf-8")
        except OSError:
            self._finding(ctx, "C_PROMPT_ERROR", "Не удалось прочитать промпт Композера")
            return
        if self.client is None:
            self.client = GigaChatClient()
        messages = [
            {"role": "system", "content": prompt + _spec_hints(spec)},
            {"role": "user", "content": json.dumps(asdict(spec), ensure_ascii=False)},
        ]
        for number in range(1, MAX_ATTEMPTS + 1):
            try:
                # Снимок сообщений не меняется после передачи клиенту.
                answer = self.client.chat([dict(m) for m in messages], temperature=0.0)
            except GigaChatError as exc:
                # Expose only a validated HTTP status, never raw exception text.
                status = re.fullmatch(r"GigaChat HTTP ([1-5][0-9]{2})", str(exc))
                detail = f"HTTP {status[1]}" if status else "API request failed (details redacted)"
                self.attempts.append(Attempt(number, "api_error", "C_LLM_ERROR", message=detail))
                self._finding(ctx, "C_LLM_ERROR", "Запрос к GigaChat не выполнен: " + detail)
                return
            if not isinstance(answer, str):
                answer = ""
            self.responses.append(answer)
            dsl = answer.strip()
            prefix = UNSUPPORTED + ":"
            if dsl.startswith(prefix) and len(dsl.splitlines()) == 1 and dsl[len(prefix):].strip():
                self.attempts.append(Attempt(number, "unsupported", UNSUPPORTED))
                self._finding(ctx, UNSUPPORTED, dsl[len(prefix):].strip())
                return
            initial_error = None
            try:
                ast = parse_dsl(dsl)
            except DSLError as error:
                initial_error = error
                normalized = _normalize_transition_order(_normalize_from(dsl))
                try:
                    if normalized == dsl:
                        raise error
                    ast = parse_dsl(normalized)
                except DSLError as final_error:
                    ast = None
                    # If normalization failed, use the remaining error. No partial AST.
                    if normalized != dsl:
                        error = final_error
                    self.attempts.append(Attempt(number, "parse_error", error.code, error.line, error.message))
                    severity = Severity.CRITICAL if number == MAX_ATTEMPTS else Severity.WARNING
                    self._finding(ctx, "C_PARSE_ERROR", f"Попытка {number}: {error.code}; {error}", severity)
                    feedback = {"code": error.code, "line": error.line, "message": error.message}
                else:
                    dsl = normalized
            if ast is not None:
                issues = _spec_issues(spec, ast)
                if not issues:
                    ctx.contract = Contract(case_id=spec.case_id, dsl=dsl, ast=ast)
                    if initial_error is None:
                        self.attempts.append(Attempt(number, "parsed", raw_syntax_valid=True, syntax_valid=True))
                    else:
                        self.attempts.append(Attempt(number, "parsed_normalized", initial_error.code,
                                                     initial_error.line, initial_error.message, syntax_valid=True))
                        self._finding(ctx, "C_DSL_NORMALIZED",
                                      "Исправлены только служебное слово from или порядок on/timeout; "
                                      "повторный разбор успешен", Severity.WARNING)
                    return
                detail = "; ".join(issues)
                self.attempts.append(Attempt(number, "spec_error", "C_SPEC_MISMATCH", message=detail,
                                             raw_syntax_valid=initial_error is None, syntax_valid=True))
                severity = Severity.CRITICAL if number == MAX_ATTEMPTS else Severity.WARNING
                self._finding(ctx, "C_SPEC_MISMATCH", f"Попытка {number}: {detail}", severity)
                feedback = {"code": "C_SPEC_MISMATCH", "line": None, "message": detail}
            if number < MAX_ATTEMPTS:
                # Fresh retry based on original facts rather than a growing dialogue.
                messages = messages[:2] + [{"role": "assistant", "content": answer},
                                          {"role": "user", "content": json.dumps({
                    "task": (
                        "Regenerate the complete DSL using the original DealSpec. "
                        "Fix the error and check every line. Return only DSL or "
                        "C_UNSUPPORTED_CONDITION: reason. Never translate DSL keywords. "
                        "Use literal ASCII 'from', not 'от', on ALL on and timeout lines. "
                        "Put ALL on lines before ANY timeout line, then terminal. "
                        "Use the exact party identifiers, labels and roles from the facts. "
                        "Include EVERY required event/actor pair, including PAY and CANCEL "
                        "when explicitly required. Preserve all deal terms and quoted names."
                    ),
                    "syntax_hint": {"transition": "on EVENT from ACTOR: STATE -> STATE",
                                    "timeout": "timeout 7d from STATE -> STATE",
                                    "note": "7d is syntax only; use the original deadline."},
                    "parser_error": feedback,
                }, ensure_ascii=False)}]
