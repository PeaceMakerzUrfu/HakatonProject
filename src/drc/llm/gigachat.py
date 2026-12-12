"""Тонкий клиент GigaChat на стандартной библиотеке.

Переменные окружения: GIGACHAT_API_KEY, GIGACHAT_SCOPE, GIGACHAT_RQUID,
GIGACHAT_MODEL, GIGACHAT_SSL_VERIFY. Секреты не логируются.
"""

from __future__ import annotations

import base64
import json
import os
import ssl
import time
import uuid
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPSHandler, Request, build_opener


class GigaChatError(RuntimeError):
    pass


class GigaChatClient:
    AUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
    API_URL = "https://api.giga.chat/v1/chat/completions"

    def __init__(
        self,
        api_key: str | None = None,
        scope: str | None = None,
        rquid: str | None = None,
        model: str | None = None,
        verify_ssl: bool | None = None,
        timeout: int = 60,
    ) -> None:
        self.api_key = api_key or os.getenv("GIGACHAT_API_KEY", "")
        self.scope = scope or os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
        self.rquid = rquid or os.getenv("GIGACHAT_RQUID") or str(uuid.uuid4())
        self.model = model or os.getenv("GIGACHAT_MODEL", "GigaChat")
        verify = verify_ssl if verify_ssl is not None else os.getenv(
            "GIGACHAT_SSL_VERIFY", "true"
        ).lower() not in {"0", "false", "no"}
        self.timeout = timeout
        self._context = ssl.create_default_context() if verify else ssl._create_unverified_context()
        self._opener = build_opener(HTTPSHandler(context=self._context))
        self._token = ""
        self._token_expires = 0.0

    def _request(self, request: Request) -> dict[str, Any]:
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
                if not isinstance(payload, dict):
                    raise GigaChatError("неверный формат ответа GigaChat")
                return payload
        except HTTPError as exc:
            # Не печатаем заголовки: там может быть токен.
            raise GigaChatError(f"GigaChat HTTP {exc.code}") from None
        except (ValueError, UnicodeError):
            raise GigaChatError("неверный JSON ответа GigaChat") from None
        except (URLError, TimeoutError) as exc:
            raise GigaChatError(f"GigaChat недоступен: {exc}") from None

    def get_token(self) -> str:
        if self._token and time.time() < self._token_expires - 30:
            return self._token
        if not self.api_key:
            raise GigaChatError("GIGACHAT_API_KEY не задан")
        data = urlencode({"scope": self.scope}).encode("utf-8")
        key = self.api_key.strip()
        # Готовый Authorization Key уже закодирован; raw Client ID:Secret — нет.
        encoded_key = base64.b64encode(key.encode("utf-8")).decode("ascii") if ":" in key else key
        request = Request(
            self.AUTH_URL,
            data=data,
            headers={
                "Authorization": f"Basic {encoded_key}",
                "RqUID": self.rquid,
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        payload = self._request(request)
        try:
            token = payload["access_token"]
            expires = int(payload["expires_at"])
            if not isinstance(token, str) or not token or expires <= 0:
                raise ValueError
        except (KeyError, ValueError, TypeError):
            raise GigaChatError("неверный ответ авторизации GigaChat") from None
        self._token = token
        self._token_expires = expires / 1000 if expires >= 10**12 else float(expires)
        return self._token

    def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> str:
        body = json.dumps(
            {
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        ).encode("utf-8")
        request = Request(
            self.API_URL,
            data=body,
            headers={
                "Authorization": f"Bearer {self.get_token()}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        payload = self._request(request)
        choices = payload.get("choices") or []
        if not choices:
            raise GigaChatError("пустой ответ GigaChat")
        try:
            content = choices[0]["message"]["content"]
            if not isinstance(content, str):
                raise TypeError
        except (KeyError, TypeError, IndexError):
            raise GigaChatError("неверный формат ответа модели") from None
        return content
