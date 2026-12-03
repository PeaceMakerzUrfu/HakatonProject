
"""Агент 1: уточняет условия сделки и извлекает DealSpec."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from drc.agents.base import Agent
from drc.llm.gigachat import GigaChatClient, GigaChatError
from drc.models import (
    Clause,
    DealClass,
    DealSpec,
    Finding,
    Party,
    PipelineContext,
    Severity,
)


class Interviewer(Agent):
    """Интервьюер, который собирает условия сделки через GigaChat."""

    name = "interviewer"

    def __init__(self, client: GigaChatClient | None = None) -> None:
        self.client = client or GigaChatClient()
        self.history: list[dict[str, str]] = []
        self.last_response: dict[str, Any] | None = None

        self.prompt_path = (
            Path(__file__).resolve().parents[1]
            / "llm"
            / "prompts"
            / "interviewer.md"
        )

    @property
    def question(self) -> str | None:
        if self.last_response is None:
            return None

        question = self.last_response.get("question")
        return question if isinstance(question, str) else None

    @property
    def need_clarification(self) -> bool:
        if self.last_response is None:
            return False

        return bool(self.last_response.get("need_clarification"))

    def _build_prompt(self, ctx: PipelineContext) -> str:
        if not self.prompt_path.exists():
            raise GigaChatError(
                f"Не найден промпт интервьюера: {self.prompt_path}"
            )

        prompt = self.prompt_path.read_text(encoding="utf-8")

        replacements = {
            "{{DEAL_TEXT}}": ctx.raw_text,
            "{{HISTORY}}": json.dumps(
                self.history,
                ensure_ascii=False,
                indent=2,
            ),
            "{{CASE_ID}}": ctx.case_id,
        }

        for marker, value in replacements.items():
            prompt = prompt.replace(marker, value)

        return prompt

    @staticmethod
    def _parse_json(content: str) -> dict[str, Any]:
        """Разбирает JSON, даже если модель добавила Markdown-обёртку."""

        content = content.strip()

        if content.startswith("```"):
            lines = content.splitlines()
            if lines and lines[-1].strip() == "```":
                content = "\n".join(lines[1:-1])

        start = content.find("{")
        end = content.rfind("}")

        if start == -1 or end == -1 or end < start:
            raise GigaChatError("GigaChat вернул ответ без JSON-объекта")

        try:
            result = json.loads(content[start : end + 1])
        except json.JSONDecodeError as exc:
            raise GigaChatError(
                f"Не удалось разобрать JSON от GigaChat: {exc}"
            ) from exc

        if not isinstance(result, dict):
            raise GigaChatError("Ответ GigaChat должен быть JSON-объектом")

        return result

    @staticmethod
    def _positive_int(value: Any, field_name: str) -> int | None:
        if value is None:
            return None

        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise GigaChatError(
                f"Поле {field_name} должно быть положительным целым числом"
            )

        return value

    @staticmethod
    def _extract_deadline_days(text: str) -> int | None:
        """Извлекает срок в днях из короткого ответа пользователя."""

        normalized = text.lower().replace("ё", "е")

        # Числовые формулировки: «3 дня», «в течение 30 дней».
        day_match = re.search(
            r"\b(\d+)\s*(?:(?:календарн|рабоч)\w*\s+)?"
            r"(?:день|дня|дней|сутки|суток)\b",
            normalized,
        )
        if day_match:
            return int(day_match.group(1))

        # Числовые формулировки в неделях.
        week_match = re.search(
            r"\b(\d+)\s*(?:недел\w*|неделю)\b",
            normalized,
        )
        if week_match:
            return int(week_match.group(1)) * 7

        word_numbers = {
            "один": 1,
            "одна": 1,
            "одну": 1,
            "одного": 1,
            "два": 2,
            "две": 2,
            "двух": 2,
            "три": 3,
            "трех": 3,
            "четыре": 4,
            "четырех": 4,
            "пять": 5,
            "пяти": 5,
            "шесть": 6,
            "шести": 6,
            "семь": 7,
            "семи": 7,
            "восемь": 8,
            "восьми": 8,
            "девять": 9,
            "девяти": 9,
            "десять": 10,
            "десяти": 10,
        }

        number_pattern = "|".join(
            sorted(word_numbers, key=len, reverse=True)
        )

        word_day_match = re.search(
            rf"\b({number_pattern})\s+"
            r"(?:день|дня|дней|сутки|суток)\b",
            normalized,
        )
        if word_day_match:
            return word_numbers[word_day_match.group(1)]

        word_week_match = re.search(
            rf"\b({number_pattern})\s+недел\w*",
            normalized,
        )
        if word_week_match:
            return word_numbers[word_week_match.group(1)] * 7

        if re.search(r"\b(?:неделю|недели)\b", normalized):
            return 7

        if re.search(r"\bполторы\s+недел\w*", normalized):
            return 11

        return None

    @staticmethod
    def _parse_deal_class(value: Any) -> DealClass | None:
        """Определяет тип сделки без зависимости от регистра."""

        if value is None or value == "":
            return None

        if not isinstance(value, str):
            raise GigaChatError("Поле deal_class должно быть строкой или null")

        normalized = value.strip().lower()

        for deal_class in DealClass:
            if (
                deal_class.value.lower() == normalized
                or deal_class.name.lower() == normalized
            ):
                return deal_class

        raise GigaChatError(f"Неизвестный тип сделки: {value}")

    def _parse_parties(
        self,
        raw_parties: Any,
        previous: list[Party] | None = None,
    ) -> list[Party]:
        """Преобразует стороны, пропуская записи без имени."""

        if raw_parties is None:
            return previous or []

        if not isinstance(raw_parties, list):
            raise GigaChatError("Поле parties должно быть массивом")

        parties: list[Party] = []

        for item in raw_parties:
            if not isinstance(item, dict):
                continue

            name = item.get("name")
            role = item.get("role") or ""
            identifier = item.get("identifier") or ""

            if not isinstance(name, str) or not name.strip():
                continue

            if not isinstance(role, str):
                role = ""

            if not isinstance(identifier, str):
                identifier = ""

            parties.append(
                Party(
                    name=name.strip(),
                    role=role.strip(),
                    identifier=identifier.strip(),
                )
            )

        if not parties and previous:
            return previous

        return parties

    def _parse_clauses(
        self,
        raw_clauses: Any,
        previous: list[Clause] | None = None,
    ) -> list[Clause]:
        """Преобразует условия сделки, пропуская неполные записи."""

        if raw_clauses is None:
            return previous or []

        if not isinstance(raw_clauses, list):
            raise GigaChatError("Поле clauses должно быть массивом")

        clauses: list[Clause] = []

        for item in raw_clauses:
            if not isinstance(item, dict):
                continue

            trigger = item.get("trigger")
            action = item.get("action")

            if (
                not isinstance(trigger, str)
                or not trigger.strip()
                or not isinstance(action, str)
                or not action.strip()
            ):
                continue

            clauses.append(
                Clause(
                    trigger=trigger.strip(),
                    action=action.strip(),
                    deadline_days=self._positive_int(
                        item.get("deadline_days"),
                        "clauses.deadline_days",
                    ),
                )
            )

        if not clauses and previous:
            return previous

        return clauses

    def _request(
        self,
        ctx: PipelineContext,
        deadline_hint: int | None = None,
    ) -> dict[str, Any]:
        prompt = self._build_prompt(ctx)

        content = self.client.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=2048,
        )

        print("\n[DEBUG] Сырой ответ GigaChat:")
        print(content)
        print("[DEBUG] Конец сырого ответа\n")

        response = self._parse_json(content)

        # Если срок удалось однозначно извлечь из ответа пользователя,
        # используем его вместо значения, которое вернула модель.
        if deadline_hint is not None:
            fields = response.get("fields")
            if fields is None:
                fields = {}

            if not isinstance(fields, dict):
                raise GigaChatError("Поле fields должно быть JSON-объектом")

            fields["deadline_days"] = deadline_hint
            response["fields"] = fields

        print("[DEBUG] Извлечённые условия:")
        print(
            json.dumps(
                response.get("fields", {}).get("clauses"),
                ensure_ascii=False,
                indent=2,
            )
        )

        self._update_context(ctx, response)
        self.last_response = response

        self.history.append(
            {
                "role": "assistant",
                "content": json.dumps(response, ensure_ascii=False),
            }
        )

        return response

    def _update_context(
        self,
        ctx: PipelineContext,
        response: dict[str, Any],
    ) -> None:
        fields = response.get("fields")

        if fields is None:
            fields = {}

        if not isinstance(fields, dict):
            raise GigaChatError("Поле fields должно быть JSON-объектом")

        raw_class = response.get("deal_class")
        deal_class = self._parse_deal_class(raw_class)

        if deal_class is None:
            deal_class = ctx.deal_class

        previous_spec = ctx.spec

        previous_parties = previous_spec.parties if previous_spec else []
        previous_clauses = previous_spec.clauses if previous_spec else []

        raw_parties = fields.get("parties", previous_parties)
        raw_clauses = fields.get("clauses", previous_clauses)

        parties = self._parse_parties(raw_parties, previous_parties)
        clauses = self._parse_clauses(raw_clauses, previous_clauses)

        amount_value = fields.get(
            "amount",
            previous_spec.amount if previous_spec else None,
        )
        amount = self._positive_int(amount_value, "amount")

        deadline_value = fields.get(
            "deadline_days",
            previous_spec.deadline_days if previous_spec else None,
        )
        deadline = self._positive_int(
            deadline_value,
            "deadline_days",
        )

        currency = fields.get(
            "currency",
            previous_spec.currency if previous_spec else "",
        )

        if currency is None:
            currency = ""

        if not isinstance(currency, str):
            raise GigaChatError("Поле currency должно быть строкой")

        if deal_class is not None:
            ctx.deal_class = deal_class
            ctx.spec = DealSpec(
                case_id=ctx.case_id,
                raw_text=ctx.raw_text,
                deal_class=deal_class,
                parties=parties,
                amount=amount,
                currency=currency,
                clauses=clauses,
                deadline_days=deadline,
            )
        elif previous_spec is not None:
            ctx.spec = DealSpec(
                case_id=ctx.case_id,
                raw_text=ctx.raw_text,
                deal_class=previous_spec.deal_class,
                parties=parties,
                amount=amount,
                currency=currency,
                clauses=clauses,
                deadline_days=deadline,
            )
            ctx.deal_class = previous_spec.deal_class
        else:
            ctx.deal_class = None

        if response.get("user_declined"):
            already_added = any(
                finding.code == "INTERVIEWER_DECLINED"
                for finding in ctx.findings
            )

            if not already_added:
                ctx.findings.append(
                    Finding(
                        code="INTERVIEWER_DECLINED",
                        severity=Severity.WARNING,
                        message=(
                            "Пользователь отказался уточнять недостающие "
                            "условия сделки."
                        ),
                        source=self.name,
                    )
                )

    def run(self, ctx: PipelineContext) -> None:
        """Первичное извлечение данных из описания сделки."""
        self._request(ctx)

    def answer(self, ctx: PipelineContext, user_answer: str) -> None:
        """Передаёт ответ пользователя и продолжает интервью."""

        if self.last_response is None:
            raise GigaChatError(
                "Сначала необходимо выполнить первичный запуск интервьюера"
            )

        current_question = (self.question or "").lower()
        deadline_hint = None

        # Не пытаемся трактовать любое число в разговоре как срок.
        # Распознавание включается только при вопросе о сроке сделки.
        if (
            "срок" in current_question
            and ctx.spec is not None
            and ctx.spec.deadline_days is None
        ):
            deadline_hint = self._extract_deadline_days(user_answer)

        self.history.append(
            {"role": "user", "content": user_answer}
        )

        self._request(ctx, deadline_hint=deadline_hint)
