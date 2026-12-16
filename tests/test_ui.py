"""Интеграция интерфейса с агентами проекта, эскроу и HTTP без внешней сети."""

import json
from http.client import HTTPConnection
from threading import Thread

import pytest

from drc.llm import GigaChatClient
from drc.runtime import TransitionError
from drc.scenario_report import write_scenario_report
from drc.ui.server import LocalServer
from drc.ui.service import DATA, InputError, api, catalog


@pytest.fixture
def delivery():
    return catalog()["samples"]["delivery"]


def step(source, *items):
    commands = [
        {"day": item} if isinstance(item, int) else {"event": item[0], "actor": item[1]}
        for item in items
    ]
    return api("step", {"source": source, "commands": commands})


FUND = ("FUND", "buyer")
CONFIRM = ("CONFIRM_DELIVERY", "buyer")
DISPUTE = ("DISPUTE", "buyer")


def test_independent_simulations_and_timeout(delivery):
    initial = api("inspect", {"source": delivery})
    assert initial["verdict"]["accepted"]
    assert initial["machine"]["actions"][0]["event"] == "FUND"
    assert step(delivery, 2, FUND, 8)["due"] == 9
    result = step(delivery, 2, FUND, 9)
    assert result["state"] == "REFUNDED"
    assert result["terminal"] and not result["actions"]
    assert result["log"][-1]["day"] == 9
    assert step(delivery)["state"] == "CREATED"
    with pytest.raises(TransitionError):
        step(delivery, FUND, 7, CONFIRM)


def test_dispute(delivery):
    path = (FUND, 2, CONFIRM, DISPUTE)
    state = step(delivery, *path)
    assert state["due"] == 5
    assert {t["actor"] for t in state["actions"]} == {"arbiter"}
    assert step(delivery, *path, ("RESOLVE_PAY", "arbiter"))["state"] == "SETTLED"
    assert step(delivery, *path, 5)["state"] == "REFUNDED"
    with pytest.raises(TransitionError):
        step(delivery, *path, ("RESOLVE_PAY", "seller"))
    with pytest.raises(TransitionError):
        step(delivery, *path, ("TIMEOUT", None))


def test_timer_chain_tracks_exact_dates():
    source = catalog()["samples"]["escrow"]
    run = step(source, ("FUND", "payer"), ("REGISTER", "registrar"), ("DISPUTE", "payer"), 10)
    assert [r["day"] for r in run["log"] if r["event"] == "TIMEOUT"] == [4, 6]
    assert run["state"] == "REFUNDED"


def test_invalid_dsl_and_deadlock():
    result = api("inspect", {"source": "not DSL"})
    assert result["line"] == 1
    assert not result["verdict"]["accepted"]
    assert "machine" not in result
    broken = catalog()["samples"]["dispute_without_exit"]
    result = api("inspect", {"source": broken})
    assert not result["verdict"]["accepted"]
    assert {f["source"] for f in result["verdict"]["findings"]} == {
        "emulator",
        "verifier",
        "critic",
    }
    assert step(broken, FUND, CONFIRM, ("PAY", "system"))["terminal"]


def test_same_report_as_cli(tmp_path):
    result = api("report", {})
    assert result["passed"] == result["total"] == 50
    assert write_scenario_report(DATA, tmp_path) == 0
    assert json.loads((tmp_path / "escrow_scenarios.json").read_text(encoding="utf-8")) == result


def test_ai_unconfigured(monkeypatch):
    monkeypatch.delenv("GIGACHAT_API_KEY", raising=False)
    assert not catalog()["ai"]
    with pytest.raises(InputError):
        api("interview", {"text": "Новая сделка"})


def test_ai_roundtrip_and_v006(monkeypatch, delivery):
    monkeypatch.setenv("GIGACHAT_API_KEY", "fake-secret-for-test")
    assert "fake-secret-for-test" not in json.dumps(catalog())
    fields = {
        "amount": 45000,
        "currency": "RUB",
        "parties": [{"name": "Иван", "role": "buyer"}, {"name": "Магазин", "role": "seller"}],
        "clauses": [{"trigger": "Доставка", "action": "Выплата"}],
    }
    answers = iter(
        [
            json.dumps({"deal_class": "delivery", "fields": fields, "question": "Какой срок?"}),
            json.dumps({"deal_class": "delivery", "fields": {**fields, "deadline_days": 7}}),
            delivery,
        ]
    )
    monkeypatch.setattr(GigaChatClient, "chat", lambda *a, **kw: next(answers))
    first = api("interview", {"text": "Доставка"})
    assert first["question"] == "Какой срок?"
    second = api("interview", {"text": "Доставка", "previous": first, "answer": "7 дней"})
    assert not second["question"]
    result = api("compose", second)
    assert api("inspect", result)["verdict"]["accepted"]
    result["source"] = result["source"].replace("45000", "46000")
    verdict = api("inspect", result)["verdict"]
    assert "V006_AMOUNT_MISMATCH" in {f["code"] for f in verdict["findings"]}


def test_only_loopback_and_same_origin():
    with LocalServer() as server:
        assert server.server_address[0] == "127.0.0.1"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:

            def request(method, path, **headers):
                connection = HTTPConnection(server.host, timeout=3)
                try:
                    connection.request(method, path, body=b"{}", headers=headers)
                    response = connection.getresponse()
                    return response.status, response.read()
                finally:
                    connection.close()

            assert request("GET", "/")[0] == 200
            assert request("GET", "/.env")[0] == 404
            assert request("GET", "/", Host="example.org")[0] == 404
            headers = {"Content-Type": "application/json", "Origin": "http://" + server.host}
            assert request("POST", "/api/catalog", **headers)[0] == 200
            headers["Origin"] = "https://example.org"
            assert request("POST", "/api/stop", **headers)[0] == 403
        finally:
            server.shutdown()
            thread.join(3)
