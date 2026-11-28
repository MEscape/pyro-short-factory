"""OpenRouter chat client. The API key comes from the environment and is never logged."""

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import truststore

ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
KEY_VARIABLES = ("OPENROUTER_API_KEY", "MEDIA_HOUSE_SECRET_OPENROUTER_API_KEY")

Transport = Callable[[dict[str, Any]], dict[str, Any]]


class AiError(RuntimeError):
    """The call failed; `retryable` says whether another model or a later try may work."""

    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True)
class ChatResult:
    text: str
    tokens_in: int
    tokens_out: int
    usd: float | None  # None when the provider did not report a cost


def api_key() -> str:
    for name in KEY_VARIABLES:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    raise AiError(f"set one of {', '.join(KEY_VARIABLES)}", retryable=False)


def http_transport(payload: dict[str, Any], *, timeout: int = 120) -> dict[str, Any]:
    truststore.inject_into_ssl()
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {api_key()}",
            "Content-Type": "application/json",
            "User-Agent": "pyro-studio/0.1",
            "X-Title": "Pyro Studio",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return json.loads(response.read())  # type: ignore[no-any-return]
    except urllib.error.HTTPError as error:
        raise AiError(
            f"HTTP {error.code}", retryable=error.code in {408, 429, 500, 502, 503, 504}
        ) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise AiError(f"network error: {type(error).__name__}", retryable=True) from error


def chat(
    model: str,
    messages: list[dict[str, Any]],
    *,
    max_tokens: int,
    temperature: float,
    json_mode: bool,
    transport: Transport = http_transport,
) -> ChatResult:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "usage": {"include": True},
        "provider": {"sort": "price", "allow_fallbacks": True, "data_collection": "deny"},
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    data = transport(payload)
    try:
        text = data["choices"][0]["message"]["content"] or ""
        usage = data.get("usage", {})
        return ChatResult(
            text,
            int(usage.get("prompt_tokens", 0)),
            int(usage.get("completion_tokens", 0)),
            float(usage["cost"]) if usage.get("cost") is not None else None,
        )
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise AiError("unreadable response", retryable=True) from error
