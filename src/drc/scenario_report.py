"""Воспроизводимый прогон сценариев на готовых DSL-контрактах."""

from __future__ import annotations

import json
from pathlib import Path

from drc.models import DealClass, DealSpec, Party
from drc.pipeline import check_dsl
from drc.runtime import TimedEvent


def _run_case(case: dict, source: str) -> dict:
    case_id = case["id"]
    spec = None
    if "spec" in case:
        fields = dict(case["spec"])
        parties = [Party(**party) for party in fields.pop("parties", [])]
        spec = DealSpec(case_id, "", DealClass(case["class"]), parties=parties, **fields)
    verdict = check_dsl(
        source,
        case_id=case_id,
        spec=spec,
        events=[TimedEvent(*event) for event in case["events"]],
        until_day=case.get("until_day"),
    )
    expected = case["expected"]
    actual_state = verdict.simulation.final_state if verdict.simulation else None
    codes = sorted({finding.code for finding in verdict.blocking_findings})
    differences = []
    if verdict.accepted != expected["accepted"]:
        differences.append("итоговый вердикт")
    if "final_state" in expected and actual_state != expected["final_state"]:
        differences.append("конечное состояние")
    missing = set(expected.get("critical_codes", [])) - set(codes)
    if missing:
        differences.append(f"отсутствуют коды {', '.join(sorted(missing))}")
    return {
        "id": case_id,
        "name": case["name"],
        "class": case["class"],
        "contract": case["contract"],
        "expected": expected,
        "actual": {
            "accepted": verdict.accepted,
            "final_state": actual_state,
            "critical_codes": codes,
        },
        "verdict": verdict.to_dict(),
        "events": case["events"],
        "until_day": case.get("until_day"),
        "differences": differences,
    }


def _summary(result: dict) -> str:
    parts = ["принять" if result["accepted"] else "отклонить"]
    if state := result.get("final_state"):
        parts.append(state)
    parts.extend(result.get("critical_codes", []))
    return ", ".join(parts)


def _markdown(report: dict) -> str:
    lines = [
        "# Вердикты по сценариям эскроу",
        "",
        "Синтетические сценарии на готовом DSL. Вердикты вынесли верификатор и эмулятор.",
        "В каждой строке проверены принятие сделки, ожидаемое состояние и указанные коды ошибок.",
        "",
        f"**Совпало {report['passed']} из {report['total']}.** "
        f"Принято {report['accepted']}, отклонено {report['total'] - report['accepted']}.",
        "",
        "| ID | Сценарий | Ожидалось | Получено | Расхождения |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in report["results"]:
        name = row["name"].replace("|", "\\|").replace("\n", " ")
        differences = ", ".join(row["differences"]) or "—"
        lines.append(
            f"| {row['id']} | {name} | {_summary(row['expected'])} | "
            f"{_summary(row['actual'])} | {differences} |"
        )
    return "\n".join(lines) + "\n"


def scenario_report(data_path: Path) -> dict:
    """Общий расчёт отчёта для CLI и локального интерфейса."""
    dataset = json.loads(data_path.read_text(encoding="utf-8"))
    cases = dataset["cases"]
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("набор должен содержать сценарии с уникальными идентификаторами")
    contracts = dataset["contracts"]
    results = [_run_case(case, "\n".join(contracts[case["contract"]])) for case in cases]
    return {
        "dataset": data_path.name,
        "total": len(results),
        "passed": sum(not row["differences"] for row in results),
        "accepted": sum(row["actual"]["accepted"] for row in results),
        "results": results,
    }


def write_scenario_report(data_path: Path, output_dir: Path) -> int:
    report = scenario_report(data_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "escrow_scenarios.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    json_path.with_suffix(".md").write_text(_markdown(report), encoding="utf-8")
    print(
        f"Совпало {report['passed']} из {report['total']}. Отчёт — {json_path.with_suffix('.md')}"
    )
    return 0 if report["passed"] == report["total"] else 1
