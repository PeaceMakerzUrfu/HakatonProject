"""CLI для локальной проверки DSL-контрактов."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from drc.agents.emulator import Emulator
from drc.agents.verifier import Verifier
from drc.dsl import parse_dsl
from drc.models import Contract, PipelineContext
from drc.pipeline import build_verdict


def check_file(path: Path) -> int:
    source = path.read_text(encoding="utf-8")
    dsl = parse_dsl(source)
    ctx = PipelineContext(raw_text=source, case_id=dsl.title)
    ctx.contract = Contract(case_id=dsl.title, dsl=source, ast=dsl)
    Verifier().run(ctx)
    Emulator().run(ctx)
    verdict = build_verdict(ctx)
    print(json.dumps(verdict.to_dict(), ensure_ascii=False, indent=2))
    return 0 if verdict.accepted else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="drc", description="Проверка DSL контрактов")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="проверить DSL-файл")
    check.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    if args.command == "check":
        return check_file(args.file)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
