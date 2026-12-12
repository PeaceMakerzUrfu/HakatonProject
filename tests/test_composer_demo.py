import json
from pathlib import Path

from drc.composer_demo import evaluate, main, summarize


DATA = Path(__file__).resolve().parents[1] / 'data/cases/composer/cases.json'


def test_offline_demo(tmp_path, capsys):
    assert main(['demo', '--offline', '--data', str(DATA), '--out-dir', str(tmp_path)]) == 0
    assert 'DSL:' in capsys.readouterr().out
    report = json.loads((tmp_path / 'offline/demo/report.json').read_text(encoding='utf-8'))
    assert report['mode'] == 'offline'
    assert report['first_pass'] == 0 and report['recovered'] == 1
    assert report['passed'] == report['total'] == 1


def test_offline_batch(tmp_path):
    assert main(['batch', '--offline', '--data', str(DATA), '--out-dir', str(tmp_path)]) == 0
    report = json.loads((tmp_path / 'offline/batch/report.json').read_text(encoding='utf-8'))
    assert report['total'] == report['parsed'] == report['passed'] == 50
    assert report['first_pass'] == 30 and report['recovered'] == 20
    assert report['requests'] == 80
    assert report['error_counts'] == {'E_INVALID_CURRENCY': 20, 'E_PARSE_LINE': 10}
    assert report['complete']
    assert len({r['id'] for r in report['results']}) == 50
    assert {r['class'] for r in report['results']} == {'delivery', 'service', 'rent', 'escrow', 'conditional'}


def test_live_response_order_regression():
    case = json.loads(DATA.read_text(encoding="utf-8"))[0]
    raw = ('deal "Доставка ноутбука"\namount 11375 RUB\nparty buyer "Заказчик 1-1" as buyer\nparty seller "Получатель 1-1" as seller\ninitial CREATED\non FUND from buyer: CREATED -> FUNDED\ntimeout 4d from FUNDED -> REFUNDED\non CONFIRM_DELIVERY from buyer: FUNDED -> DELIVERED\non PAY from system: DELIVERED -> SETTLED\nterminal SETTLED REFUNDED')

    class Client:
        def chat(self, messages, temperature=0.0):
            return raw

    row = evaluate(case, Client())
    assert row["passed"] and row["parsed"]
    assert row["responses"] == [raw]
    assert len(row["attempts"]) == 1
    assert not row["first_pass"]
    report = summarize([row], "offline", "recorded-response", "dev")
    assert report["first_request_success"] == report["normalized"] == 1
    assert report["first_pass"] == report["recovered"] == 0
    assert report["error_counts"] == {"E_INVALID_ORDER": 1}


def test_required_clauses_and_identity_are_checked():
    cases = json.loads(DATA.read_text(encoding='utf-8'))
    case = next(c for c in cases if c['id'] == 'service-02')
    good = case['offline_reference_dsl']
    wrong = good.replace('party client ', 'party buyer ').replace('from client', 'from buyer')
    wrong = wrong.replace('on CANCEL from buyer: FUNDED -> REFUNDED\n', '')
    wrong = wrong.replace('on PAY from system: CONFIRMED -> SETTLED\n', '')

    class Client:
        def __init__(self):
            self.responses = iter([wrong, good])
            self.messages = []

        def chat(self, messages, temperature=0.0):
            self.messages.append(messages)
            return next(self.responses)

    client = Client()
    row = evaluate(case, client)
    assert row['passed'] and row['syntax_parsed'] and row['first_pass']
    assert row['attempts'][0]['status'] == 'spec_error'
    feedback = json.loads(client.messages[1][-1]['content'])['parser_error']['message']
    assert 'identifier=client' in feedback and 'CANCEL from client' in feedback
    assert 'PAY from system' in feedback
    assert len(row['attempts']) == 2


def test_missing_cancel_is_not_accepted():
    case = json.loads(DATA.read_text(encoding='utf-8'))[1]
    wrong = case['offline_reference_dsl'].replace('on CANCEL from buyer: FUNDED -> REFUNDED\n', '')

    class Client:
        def chat(self, messages, temperature=0.0):
            return wrong

    row = evaluate(case, Client())
    assert row['syntax_parsed'] and not row['parsed'] and not row['passed']
    assert len(row['attempts']) == 3
    assert row['verdict']['findings'][-1]['code'] == 'C_SPEC_MISMATCH'


def test_resume_same_version(tmp_path):
    args = ['batch', '--offline', '--data', str(DATA), '--out-dir', str(tmp_path)]
    assert main(args) == 0
    path = tmp_path / 'offline/batch/report.json'
    previous = json.loads(path.read_text(encoding='utf-8'))
    previous['results'] = previous['results'][:3]
    path.write_text(json.dumps(previous), encoding='utf-8')
    assert main(args + ['--resume']) == 0
    resumed = json.loads(path.read_text(encoding='utf-8'))
    assert resumed['passed'] == 50 and resumed['results'][:3] == previous['results']


def test_resume_retries_api_case_only(tmp_path, monkeypatch):
    from drc.llm import GigaChatError
    from drc import composer_demo

    cases = json.loads(DATA.read_text(encoding='utf-8'))[:3]
    path = tmp_path / 'cases.json'
    path.write_text(json.dumps(cases), encoding='utf-8')
    args = ['batch', '--live', '--data', str(path), '--out-dir', str(tmp_path)]
    monkeypatch.setenv('GIGACHAT_API_KEY', 'test')

    class Client:
        model = 'fake'

        def __init__(self, answers):
            self.answers = iter(answers)
            self.calls = 0

        def chat(self, messages, temperature=0.0):
            self.calls += 1
            answer = next(self.answers)
            if isinstance(answer, Exception):
                raise answer
            return answer

    first = Client([cases[0]['offline_reference_dsl'], GigaChatError('GigaChat HTTP 429')])
    monkeypatch.setattr(composer_demo, 'GigaChatClient', lambda: first)
    assert main(args) == 1
    report_path = tmp_path / 'live/batch/report.json'
    before = json.loads(report_path.read_text(encoding='utf-8'))
    assert not before['complete'] and before['total'] == 2
    second = Client([c['offline_reference_dsl'] for c in cases[1:]])
    monkeypatch.setattr(composer_demo, 'GigaChatClient', lambda: second)
    assert main(args + ['--resume']) == 0
    after = json.loads(report_path.read_text(encoding='utf-8'))
    assert after['passed'] == 3 and after['results'][0] == before['results'][0]
    assert second.calls == 2
