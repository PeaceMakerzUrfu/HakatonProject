"""Офлайн-оценка статического Критика по эталонной разметке."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from drc.agents.critic import Critic
from drc.models import Contract, PipelineContext

CASES = Path(__file__).resolve().parents[1] / "data/cases/critic/cases.json"


def evaluate(case: dict) -> dict:
    """Запускает агента и сравнивает вердикт, коды и приоритеты с эталоном."""
    ctx = PipelineContext(raw_text=case["raw_text"], case_id=case["id"])
    if case["dsl"] is not None:
        ctx.contract = Contract(case_id=case["id"], dsl=case["dsl"])
    critic = Critic()
    started = perf_counter_ns()
    try:
        critic.run(ctx)
        elapsed_ms = (perf_counter_ns() - started) / 1_000_000
        report = critic.report.to_dict()
    except (TypeError, AttributeError) as exc:
        elapsed_ms = (perf_counter_ns() - started) / 1_000_000
        report = {"verdict": "error", "attacks": [], "error": type(exc).__name__}

    actual = {
        "verdict": report["verdict"],
        "findings": {a["code"]: a.get("priority", a["severity"]) for a in report["attacks"]},
    }
    expected_positive = case["expected"]["verdict"] == "reject"
    actual_positive = actual["verdict"] == "reject"
    if expected_positive:
        outcome = "TP" if actual_positive else "FN"
    else:
        outcome = "FP" if actual_positive else "TN"

    return {
        **case, "actual": actual, "report": report, "passed": case["expected"] == actual,
        "outcome": outcome, "elapsed_ms": elapsed_ms,
    }


def summarize(rows: list[dict]) -> dict:
    """Считает бинарные метрики и полное совпадение с разметкой."""
    counts = Counter(row["outcome"] for row in rows)
    tp, tn, fp, fn = (counts[key] for key in ("TP", "TN", "FP", "FN"))

    def ratio(numerator: int, denominator: int) -> float | None:
        return numerator / denominator if denominator else None

    times = [row["elapsed_ms"] for row in rows]
    return {
        "count": len(rows), "TP": tp, "TN": tn, "FP": fp, "FN": fn,
        "accuracy": ratio(tp + tn, len(rows)), "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn), "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "false_positive_rate": ratio(fp, fp + tn), "false_negative_rate": ratio(fn, fn + tp),
        "passed_percent": 100 * sum(row["passed"] for row in rows) / len(rows),
        "median_ms": median(times), "errors": sum(row["actual"]["verdict"] == "error" for row in rows),
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    """Записывает построчную таблицу, включая вход и текст правок."""
    fields = {
        "id": "ID", "group": "Набор", "category": "Категория", "description": "Сценарий",
        "dsl": "Вход DSL", "raw_text": "Вход raw_text", "expected": "Эталон и приоритет",
        "actual": "Фактический результат и приоритет", "passed": "Кейс пройден",
        "outcome": "Матрица", "elapsed_ms": "Время, мс", "fixes": "Предложенные правки",
    }
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(fields))
        writer.writerow(fields)
        for row in rows:
            values = {key: row.get(key) for key in fields}
            values["expected"] = json.dumps(row["expected"], ensure_ascii=False)
            values["actual"] = json.dumps(row["actual"], ensure_ascii=False)
            values["passed"] = "да" if row["passed"] else "нет"
            values["fixes"] = "\n".join(a["fix"] for a in row["report"]["attacks"])
            writer.writerow(values)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = [evaluate(case) for case in json.loads(CASES.read_text(encoding="utf-8"))]
    metrics = {"all": summarize(rows)}
    for group in ("baseline", "assessment"):
        metrics[group] = summarize([row for row in rows if row["group"] == group])
    for filename, result in (("metrics.json", metrics), ("results.json", rows)):
        (args.out / filename).write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    write_csv(args.out / "results.csv", rows)
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
