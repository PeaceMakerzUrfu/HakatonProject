"""Данные для интерфейса. Каждая вкладка передаёт собственную историю шагов."""

import json
import os
from dataclasses import asdict
from pathlib import Path

from drc.agents.composer import Composer
from drc.agents.critic import Critic
from drc.agents.emulator import Emulator
from drc.agents.interviewer import Interviewer
from drc.agents.verifier import Verifier
from drc.cli import FIELD_QUESTIONS, missing_required_fields, serialize_deal
from drc.composer_demo import load_spec
from drc.dsl import DSLError, parse_dsl
from drc.llm import GigaChatError
from drc.models import Contract, PipelineContext
from drc.pipeline import build_verdict, check_dsl
from drc.runtime import EscrowMachine, TransitionError
from drc.runtime.escrow import MAX_STEPS, build_scenarios
from drc.scenario_report import scenario_report

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "escrow-scenarios.json"


class InputError(ValueError):
    """Сообщение, которое можно показать пользователю."""


def load_settings():
    path = ROOT / ".env"
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in {
                "GIGACHAT_API_KEY",
                "GIGACHAT_MODEL",
                "GIGACHAT_SCOPE",
                "GIGACHAT_RQUID",
                "GIGACHAT_SSL_VERIFY",
            }:
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def catalog():
    dataset = json.loads(DATA.read_text(encoding="utf-8"))
    samples = {
        file.stem: file.read_text(encoding="utf-8-sig")
        for file in sorted((ROOT / "examples").glob("*.dsl"))
    }
    for key, lines in dataset["contracts"].items():
        samples.setdefault(key, "\n".join(lines))
    return {
        "samples": samples,
        "count": len(dataset["cases"]),
        "ai": bool(os.getenv("GIGACHAT_API_KEY", "").strip()),
    }


def replay(dsl, commands):
    if not isinstance(commands, list) or len(commands) > 500:
        raise InputError("Слишком много действий. Начните симуляцию заново.")
    machine = EscrowMachine(dsl)
    log = []
    for command in commands:
        if machine.is_terminal:
            raise TransitionError("Сделка уже завершена")
        if "day" in command:
            day = command["day"]
            if type(day) is not int or day < machine.day:
                raise TransitionError("Нельзя вернуться в прошлое. Отмените шаг.")
            # Останавливаемся на каждом сроке для точной даты в журнале.
            while (due := machine.next_deadline) is not None and due <= day:
                before = machine.state
                machine.advance_to(due)
                log.append(dict(day=due, event="TIMEOUT", source=before, target=machine.state))
            machine.advance_to(day)
        else:
            before = machine.state
            event, actor = command["event"], command["actor"]
            if event == "TIMEOUT":
                raise TransitionError("Для таймаута переведите время на нужный день")
            machine.step(event, actor)
            log.append(
                dict(day=machine.day, event=event, actor=actor, source=before, target=machine.state)
            )
    return {
        "state": machine.state,
        "terminal": machine.is_terminal,
        "day": machine.day,
        "due": machine.next_deadline,
        "actions": [asdict(t) for t in machine.available_actions],
        "limit": len(machine.trace) >= MAX_STEPS,
        "log": log,
    }


def inspect_contract(data):
    source = data["source"]
    try:
        dsl = parse_dsl(source)
    except DSLError as error:
        return {"verdict": check_dsl(source).to_dict(), "line": error.line}
    spec = load_spec(data["spec"]) if data.get("spec") else None
    ctx = PipelineContext(source, dsl.title, spec=spec, contract=Contract(dsl.title, source, dsl))
    for agent in (Verifier(), Critic(), Emulator()):
        agent.run(ctx)
    ast = dsl.to_dict()
    # Суммы в DSL целые, в JS число может потерять точность.
    ast["amount"] = str(dsl.amount)
    return {
        "contract": ast,
        "verdict": build_verdict(ctx).to_dict(),
        "paths": [asdict(p) for p in build_scenarios(dsl)],
        "machine": replay(dsl, []),
    }


def interview(data):
    text = data["text"].strip()
    if not text:
        raise InputError("Опишите сделку.")
    ctx = PipelineContext(text)
    agent = Interviewer()
    previous = data.get("previous")
    if previous:
        if len(previous["history"]) >= 41:
            raise InputError("Достигнут лимит уточнений. Начните заново.")
        agent.history = previous["history"]
        agent.last_response = previous["response"]
        if previous["spec"]:
            ctx.spec = load_spec(previous["spec"])
            ctx.deal_class = ctx.spec.deal_class
        answer = data["answer"].strip()
        if not answer:
            raise InputError("Заполните ответ.")
        agent.answer(ctx, answer)
    else:
        agent.run(ctx)
    missing = missing_required_fields(ctx)
    question = None
    if missing or agent.need_clarification:
        question = agent.question or (
            FIELD_QUESTIONS[missing[0]] if missing else "Уточните условия."
        )
    return {
        "spec": serialize_deal(ctx.spec) if ctx.spec else None,
        "question": question,
        "history": agent.history,
        "response": agent.last_response,
    }


def _normalize_spec_for_compose(spec_data: dict) -> dict:
    spec = dict(spec_data)
    parties = []
    used: set[str] = set()
    role_defaults = {
        "buyer": "buyer", "seller": "seller", "provider": "provider",
        "client": "client", "arbiter": "arbiter", "mediator": "mediator",
        "agent": "agent", "landlord": "landlord", "tenant": "tenant",
    }
    for i, party in enumerate(spec.get("parties") or [], start=1):
        party = dict(party)
        ident = (party.get("identifier") or "").strip()
        role = (party.get("role") or "").strip()
        if not ident:
            base = role_defaults.get(role, role) or f"party{i}"
            ident = base
            n = 2
            while ident in used:
                ident = f"{base}{n}"
                n += 1
        party["identifier"] = ident
        used.add(ident)
        if not party.get("name"):
            party["name"] = ident
        parties.append(party)
    spec["parties"] = parties
    # Ensure clauses are a list; keep as-is (composer/LLM handles semantics).
    spec.setdefault("clauses", [])
    spec.setdefault("currency", "RUB")
    return spec


def api(action, data):
    if action == "catalog":
        return catalog()
    if action == "inspect":
        return inspect_contract(data)
    if action == "step":
        return replay(parse_dsl(data["source"]), data["commands"])
    if action == "report":
        return scenario_report(DATA)
    if action in ("interview", "compose"):
        if not os.getenv("GIGACHAT_API_KEY", "").strip():
            raise InputError("Заполните GIGACHAT_API_KEY в .env и перезапустите интерфейс.")
        try:
            if action == "interview":
                return interview(data)
            spec_data = _normalize_spec_for_compose(data["spec"])
            spec = load_spec(spec_data)
            ctx = PipelineContext(spec.raw_text, spec.case_id, spec=spec)
            Composer().run(ctx)
            if ctx.contract is None:
                raise InputError(ctx.findings[-1].message)
            return {
                "source": ctx.contract.dsl,
                "spec": spec_data,
                "notes": [f.message for f in ctx.findings],
            }
        except GigaChatError:
            raise InputError("Сбой GigaChat. Проверьте подключение, ключ и ответ модели.") from None
    raise InputError("Неизвестный запрос.")
