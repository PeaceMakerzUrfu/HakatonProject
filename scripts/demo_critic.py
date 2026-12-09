"""Локальная демонстрация Критика на синтетических DSL-контрактах."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from drc.agents.critic import Critic
from drc.agents.emulator import Emulator
from drc.agents.verifier import Verifier
from drc.dsl import parse_dsl
from drc.models import Contract, PipelineContext
from drc.pipeline import build_verdict


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", metavar="DSL", type=Path, nargs="+")
    args = parser.parse_args()
    reports = []
    for path in args.files:
        dsl = path.read_text(encoding="utf-8")
        contract = Contract(path.stem, dsl, parse_dsl(dsl))
        ctx = PipelineContext(raw_text="", case_id=path.stem, contract=contract)
        Verifier().run(ctx)
        critic = Critic()
        critic.run(ctx)
        Emulator().run(ctx)
        assert critic.report is not None
        reports.append({
            "файл": str(path),
            "критик": critic.report.to_dict(),
            "итог": build_verdict(ctx).to_dict(),
        })
    print(json.dumps(reports, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
