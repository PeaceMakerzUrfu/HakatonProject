"""Демо и отдельный бенчмарк Композера (без зависимости от Интервьюера)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from drc.agents.composer import PROMPT_PATH, Composer
from drc.agents.critic import Critic
from drc.agents.emulator import Emulator
from drc.agents.verifier import Verifier
from drc.llm import GigaChatClient
from drc.models import Clause, DealClass, DealSpec, Party, PipelineContext
from drc.pipeline import build_verdict
from drc.runtime import TimedEvent, simulate

DATA = Path('data/cases/composer/cases.json')
OUT = Path('data/generated/composer')


class OfflineClient:
    """Подставные ответы для проверки инфраструктуры, не генеративная модель."""

    def __init__(self, reference: str, faults: int = 0):
        self.reference = reference
        self.faults = faults
        self.calls = 0
        self.model = 'offline-fixture'

    def chat(self, messages, temperature=0.0, max_tokens=2048):
        self.calls += 1
        if self.calls <= self.faults:
            if self.calls == 1:
                return self.reference.replace(' RUB', ' USD', 1)
            return '```dsl\n' + self.reference + '\n```'
        return self.reference


def load_spec(data: dict) -> DealSpec:
    fields = dict(data)
    fields['deal_class'] = DealClass(fields['deal_class'])
    fields['parties'] = [Party(**p) for p in fields.get('parties', [])]
    fields['clauses'] = [Clause(**c) for c in fields.get('clauses', [])]
    return DealSpec(**fields)


def evaluate(case: dict, client) -> dict:
    spec = load_spec(case['spec'])
    ctx = PipelineContext(raw_text=spec.raw_text, case_id=spec.case_id,
                          deal_class=spec.deal_class, spec=spec)
    composer = Composer(client)
    started = perf_counter()
    composer.run(ctx)
    scenarios = []
    if ctx.contract is not None:
        for agent in (Verifier(), Critic(), Emulator()):
            agent.run(ctx)
        for scenario in case.get('expected_scenarios', []):
            result = simulate(ctx.contract.ast, [TimedEvent(*e) for e in scenario['events']],
                              until_day=scenario.get('until_day'))
            scenarios.append({'name': scenario['name'], 'expected': scenario['final_state'],
                              'actual': result.final_state, 'ok': result.ok and
                              result.final_state == scenario['final_state'], 'error': result.error})
    verdict = build_verdict(ctx)
    expected_count = len(case.get('expected_scenarios', []))
    return {'id': case['id'], 'split': case.get('split', 'manual'), 'class': spec.deal_class.value,
            'dsl': ctx.contract.dsl if ctx.contract else None,
            'attempts': [asdict(a) for a in composer.attempts],
            'responses': composer.responses,
            'parsed': ctx.contract is not None,
            'first_pass': bool(composer.attempts and composer.attempts[0].raw_syntax_valid),
            'syntax_parsed': any(a.syntax_valid for a in composer.attempts),
            'passed': verdict.accepted and len(scenarios) == expected_count and
            all(s['ok'] for s in scenarios), 'verdict': verdict.to_dict(),
            'scenarios': scenarios, 'elapsed_seconds': round(perf_counter() - started, 4)}


def summarize(rows: list[dict], mode: str, model: str, split: str) -> dict:
    errors = Counter(a['error_code'] for r in rows for a in r['attempts'] if a['error_code'])
    unresolved = Counter(a['error_code'] for r in rows if not r['parsed']
                         for a in r['attempts'][-1:] if a['error_code'])
    return {'mode': mode, 'model': model, 'split': split, 'prompt_version': 'v5',
            'prompt_sha256': hashlib.sha256(PROMPT_PATH.read_bytes()).hexdigest(),
            'temperature': 0, 'total': len(rows),
            'first_pass': sum(r['first_pass'] for r in rows),
            'syntax_parsed': sum(r.get('syntax_parsed', r['parsed']) for r in rows),
            'parsed': sum(r['parsed'] for r in rows),
            'recovered': sum(r['parsed'] and len(r['attempts']) > 1 for r in rows),
            'first_request_success': sum(r['parsed'] and len(r['attempts']) == 1 for r in rows),
            'normalized': sum(any(a['status'] == 'parsed_normalized' for a in r['attempts'])
                              for r in rows),
            'passed': sum(r['passed'] for r in rows),
            'requests': sum(len(r['attempts']) for r in rows),
            'error_counts': dict(errors), 'unresolved_errors': dict(unresolved), 'results': rows}


def write_report(report: dict, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    temporary = output / 'report.json.tmp'
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(output / 'report.json')
    lines = ['# Отчёт Композера', '', f"Режим: **{report['mode']}**. Модель: {report['model']}.",
             'Offline — подставные ответы, не измерение качества GigaChat.' if report['mode'] == 'offline'
             else 'Live — реальные ответы модели на синтетические DealSpec.', '',
             f"- Кейсов: {report['total']} из {report['requested']} запрошенных", f"- Сырой DSL корректен с первой попытки: {report['first_pass']}",
             f"- Успех с первого запроса (включая нормализацию): {report['first_request_success']}",
             f"- Нормализован синтаксис или порядок секций: {report['normalized']}",
             f"- Синтаксически разобраны: {report['syntax_parsed']}",
             f"- Созданы контракты после проверок Композера: {report['parsed']}", f"- Исправлено retry: {report['recovered']}",
             f"- Прошли проверки и ожидаемые сценарии: {report['passed']}",
             f"- Запросов к клиенту: {report['requests']}", '', '## Ошибки попыток', '',
             *[f'- {code}: {count}' for code, count in report['error_counts'].items()], '',
             '## Кейсы', '', '| ID | Попытки | Парсер | Проверки | Ошибки |', '|---|---:|---|---|---|']
    for row in report['results']:
        errors = ', '.join(a['error_code'] for a in row['attempts'] if a['error_code']) or '—'
        lines.append(f"| {row['id']} | {len(row['attempts'])} | "
                     f"{'OK' if row['parsed'] else 'FAIL'} | {'OK' if row['passed'] else 'FAIL'} | {errors} |")
    (output / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['demo', 'batch'])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--offline', action='store_true')
    mode.add_argument('--live', action='store_true')
    parser.add_argument('--data', type=Path, default=DATA)
    parser.add_argument('--split', choices=['dev', 'test', 'all'], default='all')
    parser.add_argument('--case', help='ID для demo')
    parser.add_argument('--out-dir', type=Path, default=OUT)
    parser.add_argument('--resume', action='store_true', help='Продолжить незавершённый batch той же версии')
    args = parser.parse_args(argv)
    if args.live and not os.getenv('GIGACHAT_API_KEY'):
        parser.error('для --live задайте GIGACHAT_API_KEY в окружении')
    try:
        cases = json.loads(args.data.read_text(encoding='utf-8'))
        cases = [c for c in cases if args.split == 'all' or c['split'] == args.split]
        if args.case:
            cases = [c for c in cases if c['id'] == args.case]
        if not cases:
            parser.error('нет подходящих кейсов')
    except (OSError, ValueError, KeyError) as error:
        parser.error(f'не удалось прочитать набор: {error}')
    if args.command == 'demo':
        cases = cases[:1]
    elif args.case:
        parser.error('--case только для demo')
    live_client = GigaChatClient() if args.live else None
    mode_name = 'live' if args.live else 'offline'
    model_name = live_client.model if live_client else 'offline-fixture'
    output = args.out_dir / mode_name / args.command
    if args.command == 'batch' and args.split != 'all':
        output = output / args.split
    data_hash = hashlib.sha256(args.data.read_bytes()).hexdigest()
    prompt_hash = hashlib.sha256(PROMPT_PATH.read_bytes()).hexdigest()
    rows = []
    if args.resume:
        if args.command != 'batch':
            parser.error('--resume только для batch')
        try:
            previous = json.loads((output / 'report.json').read_text(encoding='utf-8'))
            if any(previous.get(k) != v for k, v in {
                'mode': mode_name, 'model': model_name, 'split': args.split,
                'prompt_version': 'v5', 'prompt_sha256': prompt_hash,
                'data_sha256': data_hash, 'requested': len(cases),
            }.items()):
                parser.error('отчёт другой версии, модели или набора: используйте новый --out-dir')
            rows = previous['results']
            if [r['id'] for r in rows] != [c['id'] for c in cases[:len(rows)]]:
                parser.error('отчёт не совпадает с порядком кейсов')
            # Retry only the interrupted API case; other completed outcomes stay unchanged.
            if rows and any(a['status'] == 'api_error' for a in rows[-1]['attempts']):
                rows.pop()
        except (OSError, ValueError, KeyError, TypeError) as error:
            parser.error(f'не удалось продолжить прогон: {error}')

    def checkpoint():
        report = summarize(rows, mode_name, model_name, args.split)
        report['requested'] = len(cases)
        report['data_sha256'] = data_hash
        report['complete'] = len(rows) == len(cases) and not any(
            a['status'] == 'api_error' for row in rows for a in row['attempts'])
        write_report(report, output)
        return report

    for i, case in enumerate(cases[len(rows):], start=len(rows)):
        # 50-case smoke test deliberately includes 10 one-retry and 10 two-retry cases.
        faults = (i % 5 == 1) + 2 * (i % 5 == 2) if args.command == 'batch' else 1
        client = live_client if live_client is not None else OfflineClient(case['offline_reference_dsl'], faults)
        row = evaluate(case, client)
        rows.append(row)
        print(f"{row['id']}: attempts={len(row['attempts'])}, parsed={row['parsed']}, passed={row['passed']}")
        checkpoint()
        if args.live and any(a['status'] == 'api_error' for a in row['attempts']):
            print('Прогон остановлен из-за ошибки API; отчёт неполный.')
            break
    if args.command == 'demo':
        print('\nDSL:\n' + (rows[0]['dsl'] or '(контракт не создан)'))
        print(json.dumps(rows[0], ensure_ascii=False, indent=2))
    report = checkpoint()
    print(f"{report['passed']}/{report['total']} прошли. Отчёт: {output / 'report.md'}")
    return 0 if report['complete'] and report['passed'] == report['total'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
