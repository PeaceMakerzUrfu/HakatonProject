"""CLI для локальной проверки DSL-контрактов."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from drc.pipeline import check_dsl


def check_file(path: Path) -> int:
    source = path.read_text(encoding="utf-8")
    verdict = check_dsl(source)
    print(json.dumps(verdict.to_dict(), ensure_ascii=False, indent=2))
    return 0 if verdict.accepted else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="drc", description="Проверка DSL контрактов")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="проверить DSL-файл")
    check.add_argument("file", type=Path)
    scenarios = sub.add_parser("scenarios", help="прогнать набор сценариев и собрать вердикты")
    scenarios.add_argument("--data", type=Path, default=Path("data/escrow-scenarios.json"))
    scenarios.add_argument("--out-dir", type=Path, default=Path("data/generated"))
    args = parser.parse_args(argv)
    if args.command == "check":
        return check_file(args.file)
    if args.command == "scenarios":
        from drc.scenario_report import write_scenario_report

        try:
            return write_scenario_report(args.data, args.out_dir)
        except (OSError, ValueError, KeyError) as error:
            scenarios.error(f"не удалось прогнать набор {args.data}: {error}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
