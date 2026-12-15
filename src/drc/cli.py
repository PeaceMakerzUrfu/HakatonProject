"""CLI для интервьюирования сделок и проверки DSL-контрактов."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from drc.agents.interviewer import Interviewer
from drc.llm.gigachat import GigaChatError
from drc.models import DealSpec, PipelineContext
from drc.pipeline import check_dsl


FIELD_QUESTIONS = {
    "parties": "Укажите участников сделки и их роли.",
    "amount": "Укажите сумму сделки.",
    "conditions": (
        "Опишите условия сделки: что должно произойти "
        "и какое действие после этого выполняется?"
    ),
    "deadline": "Укажите срок выполнения сделки в днях.",
    "deal_class": "Уточните, что именно представляет собой сделка.",
}


def missing_required_fields(ctx: PipelineContext) -> list[str]:
    """Определяет обязательные поля, которых ещё не хватает."""
    if ctx.spec is None:
        return ["deal_class"]

    return ctx.spec.missing_fields()


def serialize_deal(spec: DealSpec) -> dict[str, Any]:
    """Преобразует DealSpec в обычный JSON-совместимый словарь."""

    return {
        "case_id": spec.case_id,
        "raw_text": spec.raw_text,
        "deal_class": spec.deal_class.value,
        "parties": [
            {
                "name": party.name,
                "role": party.role,
                "identifier": party.identifier,
            }
            for party in spec.parties
        ],
        "amount": spec.amount,
        "currency": spec.currency,
        "clauses": [
            {
                "trigger": clause.trigger,
                "action": clause.action,
                "deadline_days": clause.deadline_days,
            }
            for clause in spec.clauses
        ],
        "deadline_days": spec.deadline_days,
    }


def save_deal_json(spec: DealSpec) -> Path:
    """Сохраняет сделку в JSON, не перезаписывая существующие файлы."""

    output_dir = Path(__file__).resolve().parents[2] / "output" / "deals"
    output_dir.mkdir(parents=True, exist_ok=True)

    safe_name = re.sub(
        r"[^A-Za-zА-Яа-яЁё0-9._-]+",
        "_",
        spec.case_id,
    ).strip("._-")

    if not safe_name:
        safe_name = "deal"

    data = serialize_deal(spec)
    counter = 1

    while True:
        suffix = "" if counter == 1 else f"_{counter}"
        file_path = output_dir / f"{safe_name}{suffix}.json"

        try:
            with file_path.open("x", encoding="utf-8") as file:
                json.dump(
                    data,
                    file,
                    ensure_ascii=False,
                    indent=2,
                )
                file.write("\n")

            return file_path

        except FileExistsError:
            counter += 1


def check_file(path: Path) -> int:
    """Проверяет DSL-файл."""
    source = path.read_text(encoding="utf-8")
    verdict = check_dsl(source)
    print(json.dumps(verdict.to_dict(), ensure_ascii=False, indent=2))
    return 0 if verdict.accepted else 1


def print_deal(ctx: PipelineContext, interviewer: Interviewer) -> None:
    """Показывает готовую или промежуточную структуру сделки."""
    spec = ctx.spec
    response = interviewer.last_response or {}

    fields = response.get("fields")
    if not isinstance(fields, dict):
        fields = {}

    response_class = response.get("deal_class")
    deal_class = (
        spec.deal_class.value
        if spec is not None
        else response_class or "пока не определён"
    )

    amount = spec.amount if spec else fields.get("amount")
    currency = spec.currency if spec else fields.get("currency", "RUB")
    deadline = (
        spec.deadline_days
        if spec
        else fields.get("deadline_days")
    )
    parties = spec.parties if spec else fields.get("parties", [])
    clauses = spec.clauses if spec else fields.get("clauses", [])

    print("\n========== СОБРАННАЯ СДЕЛКА ==========")
    print(f"Описание: {ctx.raw_text}")
    print(f"Тип сделки: {deal_class}")
    print(f"Номер дела: {ctx.case_id}")
    print(f"Сумма: {amount if amount is not None else 'не указана'}")
    print(f"Валюта: {currency or 'не указана'}")
    print(
        f"Общий срок: {deadline if deadline is not None else 'не указан'}"
    )

    print("\nСтороны:")
    if isinstance(parties, list) and parties:
        for party in parties:
            if isinstance(party, dict):
                name = party.get("name") or "имя не указано"
                role = party.get("role") or "роль не указана"
                identifier = party.get("identifier") or ""
            else:
                name = getattr(party, "name", "имя не указано")
                role = getattr(party, "role", "роль не указана")
                identifier = getattr(party, "identifier", "")

            line = f"- {name} ({role})"
            if identifier:
                line += f", идентификатор: {identifier}"
            print(line)
    else:
        print("- Пока не указаны")

    print("\nУсловия сделки:")
    if isinstance(clauses, list) and clauses:
        for clause in clauses:
            if isinstance(clause, dict):
                trigger = clause.get("trigger") or "не указано"
                action = clause.get("action") or "не указано"
                clause_deadline = clause.get("deadline_days")
            else:
                trigger = getattr(clause, "trigger", "не указано")
                action = getattr(clause, "action", "не указано")
                clause_deadline = getattr(
                    clause,
                    "deadline_days",
                    None,
                )

            print(f"- Когда: {trigger}")
            print(f"  Действие: {action}")
            if clause_deadline is not None:
                print(f"  Срок: {clause_deadline} дн.")
    else:
        print("- Пока не указаны")

    missing = missing_required_fields(ctx)
    if missing:
        print("\nЧто ещё нужно уточнить:")
        for field in missing:
            print(f"- {field}")

    print("======================================\n")


def ask_clarifications(
    interviewer: Interviewer,
    ctx: PipelineContext,
    max_turns: int = 20,
) -> bool:
    """Уточняет данные, пока модель или структура сделки требуют этого."""
    turns = 0

    while interviewer.need_clarification or missing_required_fields(ctx):
        if turns >= max_turns:
            print("Достигнут лимит уточнений. Завершаем интервью.")
            return False

        question = interviewer.question
        if not question:
            missing = missing_required_fields(ctx)
            if missing:
                question = FIELD_QUESTIONS.get(
                    missing[0],
                    "Уточните недостающую информацию о сделке.",
                )
            else:
                print(
                    "Модель запросила уточнение, "
                    "но не сформировала вопрос."
                )
                return False

        print(f"\nИнтервьюер: {question}")
        answer = input("Вы: ").strip()

        if answer.lower() in {"/выход", "выход", "отмена"}:
            print("Интервью отменено.")
            return False

        if answer.lower() == "/показать":
            print_deal(ctx, interviewer)
            continue

        if not answer:
            print("Пожалуйста, введите ответ.")
            continue

        interviewer.answer(ctx, answer)
        turns += 1

    return True


def interview() -> int:
    """Запускает интерактивное интервью сделки."""
    print("\n========== DRC: ИНТЕРВЬЮЕР ==========")
    print("Опишите сделку обычным языком.")
    print("Для отмены введите /выход.")
    print("Для просмотра собранных данных введите /показать.\n")

    raw_text = input("Описание сделки: ").strip()
    if not raw_text:
        print("Описание сделки не может быть пустым.")
        return 1

    ctx = PipelineContext(raw_text=raw_text, case_id="manual")
    interviewer = Interviewer()

    try:
        interviewer.run(ctx)

        if not ask_clarifications(interviewer, ctx):
            return 1

        if ctx.spec is None:
            print(
                "\nНе удалось определить тип сделки. "
                "Пока невозможно сформировать DealSpec."
            )
            print_deal(ctx, interviewer)
            return 1

        while True:
            missing = missing_required_fields(ctx)
            if missing:
                print(
                    "\nСделка пока не готова к подтверждению. "
                    "Нужно уточнить обязательные данные."
                )
                if not ask_clarifications(interviewer, ctx):
                    return 1
                continue

            print_deal(ctx, interviewer)

            decision = input(
                "Подтверждаете сделку? [д/н]: "
            ).strip().lower()

            if decision in {"д", "да", "y", "yes"}:
                file_path = save_deal_json(ctx.spec)
                print("\nСделка подтверждена.")
                print(f"JSON для Composer сохранён: {file_path}")
                return 0

            if decision in {"н", "нет", "n", "no"}:
                correction = input(
                    "Напишите, что нужно исправить: "
                ).strip()

                if not correction:
                    print("Укажите, что именно нужно исправить.")
                    continue

                if correction.lower() == "/показать":
                    continue

                if correction.lower() in {"/выход", "выход", "отмена"}:
                    print("Интервью отменено.")
                    return 1

                interviewer.answer(ctx, correction)

                if not ask_clarifications(interviewer, ctx):
                    return 1

                if ctx.spec is None:
                    print("Не удалось собрать DealSpec после исправления.")
                    print_deal(ctx, interviewer)
                    return 1

                continue

            print("Введите «д» для подтверждения или «н» для исправления.")

    except (GigaChatError, OSError, ValueError) as exc:
        print(f"\nОшибка интервьюера: {exc}")
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="drc",
        description="Интервьюирование сделок и проверка DSL-контрактов",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="проверить DSL-файл")
    check.add_argument("file", type=Path)

    scenarios = sub.add_parser(
        "scenarios",
        help="прогнать набор сценариев и собрать вердикты",
    )
    scenarios.add_argument(
        "--data",
        type=Path,
        default=Path("data/escrow-scenarios.json"),
    )
    scenarios.add_argument(
        "--out-dir",
        type=Path,
        default=Path("data/generated"),
    )

    sub.add_parser("interview", help="начать интервью сделки")

    args = parser.parse_args(argv)

    if args.command == "check":
        return check_file(args.file)

    if args.command == "scenarios":
        from drc.scenario_report import write_scenario_report

        try:
            return write_scenario_report(args.data, args.out_dir)
        except (OSError, ValueError, KeyError) as error:
            scenarios.error(f"не удалось прогнать набор {args.data}: {error}")

    if args.command == "interview":
        return interview()

    return 2


if __name__ == "__main__":
    raise SystemExit(main())