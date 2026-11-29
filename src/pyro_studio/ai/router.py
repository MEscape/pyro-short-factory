"""Task router: picks the model, enforces the project budget, falls back, validates JSON, logs cost."""

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from pyro_studio.ai.cache import AnswerCache
from pyro_studio.ai.client import AiError, ChatResult, Transport, chat, http_transport
from pyro_studio.ai.ledger import Ledger
from pyro_studio.ai.registry import ModelSpec, Registry

CHARS_PER_TOKEN = 3.0  # deliberately pessimistic, so the budget check errs on the safe side


IMAGE_TOKENS = 1500  # a picture costs about this many input tokens, whatever its base64 length


def _chars(content: Any) -> int:
    """Characters of a message for the budget estimate; image payloads count as a fixed size."""
    if isinstance(content, list):
        return sum(
            IMAGE_TOKENS * int(CHARS_PER_TOKEN)
            if p.get("type") == "image_url"
            else len(str(p.get("text", "")))
            for p in content
        )
    return len(str(content))


class BudgetExceededError(RuntimeError):
    pass


@dataclass(frozen=True)
class Answer[T]:
    value: T
    model: str
    usd: float
    tried: tuple[str, ...]


def parse_json(text: str) -> Any:
    """JSON from an answer, tolerating a markdown fence or text around the object."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end <= start:
            raise
        return json.loads(cleaned[start : end + 1])


class Router:
    def __init__(
        self,
        registry: Registry,
        ledger: Ledger,
        *,
        project: str,
        transport: Transport = http_transport,
        budget_usd: float | None = None,
        cache: AnswerCache | None = None,
        debug_dir: Path | None = None,
    ) -> None:
        self.registry, self.ledger, self.project = registry, ledger, project
        self.cache, self.debug_dir = cache, debug_dir
        self.transport = transport
        self.budget = registry.project_budget_usd if budget_usd is None else budget_usd

    def remaining(self) -> float:
        return self.budget - self.ledger.spent(self.project)

    def _estimate(self, spec: ModelSpec, messages: list[dict[str, Any]], max_out: int) -> float:
        chars = sum(_chars(m.get("content", "")) for m in messages)
        return spec.cost(int(chars / CHARS_PER_TOKEN) + 50, max_out)

    def complete[T: BaseModel](
        self, task: str, messages: list[dict[str, Any]], schema: type[T], *, cache: bool | None = None
    ) -> Answer[T]:
        route = self.registry.route(task)
        use_cache = self.cache is not None and (route.temperature <= 0.3 if cache is None else cache)
        if not use_cache or self.cache is None:
            return self._complete(task, messages, schema)
        key = self.cache.key(task, messages, tuple(c.id for c in route.candidates))
        with self.cache.lock_for(key):
            hit = self.cache.get(key)
            if hit is not None:
                return Answer(schema.model_validate_json(hit[1]), hit[0], 0.0, ("cache",))
            answer = self._complete(task, messages, schema)
            self.cache.put(key, answer.model, answer.value.model_dump_json())
            return answer

    def _complete[T: BaseModel](
        self, task: str, messages: list[dict[str, Any]], schema: type[T]
    ) -> Answer[T]:
        route = self.registry.route(task)
        tried: list[str] = []
        last_error = "no candidate was affordable"
        for spec in route.candidates:
            estimate = self._estimate(spec, messages, route.max_output_tokens)
            if estimate > self.remaining():
                last_error = f"{spec.id} would exceed the budget (estimate ${estimate:.4f}, left ${self.remaining():.4f})"
                continue
            tried.append(spec.id)
            started = time.monotonic()
            try:
                result: ChatResult = chat(
                    spec.id,
                    messages,
                    max_tokens=route.max_output_tokens,
                    temperature=route.temperature,
                    json_mode="json" in route.needs,
                    transport=self.transport,
                )
                usd = (
                    result.usd
                    if result.usd is not None
                    else spec.cost(result.tokens_in, result.tokens_out)
                )
                value = schema.model_validate(parse_json(result.text))
            except AiError as error:
                self._log(task, spec, 0, 0, 0.0, started, False, str(error))
                last_error = f"{spec.id}: {error}"
                if not error.retryable:
                    raise
                continue
            except (json.JSONDecodeError, ValidationError) as error:
                # the call was paid for even though the answer is unusable; keep it for diagnosis
                self._keep_invalid(task, spec.id, result.text, error)
                self._log(
                    task,
                    spec,
                    result.tokens_in,
                    result.tokens_out,
                    usd,
                    started,
                    False,
                    "invalid answer",
                )
                last_error = f"{spec.id}: answer did not match the schema ({type(error).__name__})"
                continue
            self._log(task, spec, result.tokens_in, result.tokens_out, usd, started, True, None)
            return Answer(value, spec.id, usd, tuple(tried))
        if not tried:
            raise BudgetExceededError(last_error)
        raise AiError(f"all candidates failed for {task}: {last_error}", retryable=False)

    def _keep_invalid(self, task: str, model: str, text: str, error: Exception) -> None:
        if self.debug_dir is None:
            return
        self.debug_dir.mkdir(parents=True, exist_ok=True)
        name = f"{int(time.time())}_{task}_{model.replace('/', '_')}.txt"
        body = f"{type(error).__name__}: {str(error)[:1500]}" + chr(10) * 2 + text
        (self.debug_dir / name).write_text(body, encoding="utf-8")

    def _log(
        self,
        task: str,
        spec: ModelSpec,
        tin: int,
        tout: int,
        usd: float,
        started: float,
        ok: bool,
        error: str | None,
    ) -> None:
        self.ledger.record(
            project=self.project,
            task=task,
            model=spec.id,
            tokens_in=tin,
            tokens_out=tout,
            usd=usd,
            latency_ms=round((time.monotonic() - started) * 1000),
            ok=ok,
            error=error,
        )
