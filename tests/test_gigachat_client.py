import base64
import time

import pytest

from drc.llm import GigaChatClient, GigaChatError


@pytest.mark.parametrize('raw', [False, True])
@pytest.mark.parametrize('milliseconds', [False, True])
def test_authorization_and_cache(monkeypatch, raw, milliseconds):
    pair = 'client:secret'
    key = base64.b64encode(pair.encode()).decode()
    client = GigaChatClient(api_key=pair if raw else key)
    requests = []
    expires = int(time.time()) + 1800

    def request(req):
        requests.append(req)
        return {'access_token': 'test-token', 'expires_at': expires * (1000 if milliseconds else 1)}

    monkeypatch.setattr(client, '_request', request)
    assert client.get_token() == client.get_token() == 'test-token'
    assert len(requests) == 1
    assert requests[0].get_header('Authorization') == f'Basic {key}'
    assert client._token_expires == expires


def test_expired_token_is_refreshed(monkeypatch):
    client = GigaChatClient(api_key='key')
    client._token = 'old'
    client._token_expires = time.time() - 1
    monkeypatch.setattr(client, '_request', lambda req: {'access_token': 'new', 'expires_at': int(time.time()) + 1800})
    assert client.get_token() == 'new'


def test_malformed_chat_response(monkeypatch):
    client = GigaChatClient(api_key='key')
    monkeypatch.setattr(client, 'get_token', lambda: 'test')
    monkeypatch.setattr(client, '_request', lambda req: {'choices': [{'message': {}}]})
    with pytest.raises(GigaChatError):
        client.chat([])
