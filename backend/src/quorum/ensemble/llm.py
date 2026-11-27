"""LLM access for the ensemble (ARCHITECTURE §4). One small interface so tests use a fake client;
every call is recorded with model id, prompt hash, latency and status."""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Callable
from typing import Any, Protocol

from quorum.db.session import REPO_ROOT
from quorum.ensemble.schemas import CallRecord

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class LLMError(Exception):
    """The call failed (network, refusal, timeout); the caller falls back to the policy."""

    def __init__(self, message: str, status: str = "error") -> None:
        super().__init__(message)
        self.status = status


class LLMClient(Protocol):
    model_id: str

    def complete(
        self, node: str, system: str, prompt: str, schema: dict[str, Any] | None, timeout_s: float
    ) -> str: ...


def api_key() -> str | None:
    """ANTHROPIC_API_KEY from the environment, else from the repo's `.env` (gitignored)."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        return key
    env = REPO_ROOT / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            name, _, value = line.strip().partition("=")
            if name.strip() == "ANTHROPIC_API_KEY" and value.strip():
                return value.strip().strip('"').strip("'")
    return None


class AnthropicLLM:
    """Claude through the official SDK: structured output for persona answers, effort low for the
    20 s per-agent budget (PRD), server-side refusal fallback."""

    def __init__(self, key: str, model_id: str | None = None) -> None:
        import anthropic

        self.model_id = model_id or os.environ.get("QUORUM_LLM_MODEL") or DEFAULT_MODEL
        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=key, max_retries=0)

    def complete(
        self, node: str, system: str, prompt: str, schema: dict[str, Any] | None, timeout_s: float
    ) -> str:
        a = self._anthropic
        config: dict[str, Any] = {"effort": "low"}
        if schema is not None:
            config["format"] = {"type": "json_schema", "schema": schema}
        try:
            # plain dicts for the SDK's TypedDict params; the API validates them
            resp = self._client.beta.messages.create(  # type: ignore[call-overload]
                model=self.model_id,
                max_tokens=4000,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config=config,
                betas=[FALLBACK_BETA],
                fallbacks="default",
                timeout=timeout_s,
            )
        except a.APITimeoutError as e:
            raise LLMError("timed out", "timeout") from e
        except a.RateLimitError as e:
            raise LLMError("rate limited") from e
        except a.APIStatusError as e:
            raise LLMError(f"API error {e.status_code}") from e
        except a.APIConnectionError as e:
            raise LLMError("network error") from e
        if resp.stop_reason == "refusal":
            raise LLMError("the model declined", "rejected")
        if resp.stop_reason == "max_tokens":
            raise LLMError("answer cut off")
        return "".join(b.text for b in resp.content if b.type == "text")


class FakeLLM:
    """Scripted answers per node for tests: a list is consumed in order; a callable gets the
    prompt. Raising `LLMError` from a callable simulates failures and timeouts."""

    def __init__(
        self, script: dict[str, list[str] | Callable[[str], str]], model_id: str = "fake-llm"
    ) -> None:
        self.model_id = model_id
        self.script = {k: (list(v) if isinstance(v, list) else v) for k, v in script.items()}
        self.prompts: dict[str, list[str]] = {}

    def complete(
        self, node: str, system: str, prompt: str, schema: dict[str, Any] | None, timeout_s: float
    ) -> str:
        self.prompts.setdefault(node, []).append(prompt)
        item = self.script.get(node)
        if item is None:
            raise LLMError(f"no scripted answer for {node}")
        if callable(item):
            return item(prompt)
        if not item:
            raise LLMError(f"script for {node} exhausted")
        return item.pop(0)


def prompt_hash(system: str, prompt: str, schema: dict[str, Any] | None) -> str:
    blob = json.dumps([system, prompt, schema], sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def run_call(
    llm: LLMClient,
    node: str,
    system: str,
    prompt: str,
    schema: dict[str, Any] | None,
    timeout_s: float,
    calls: list[CallRecord],
) -> str:
    """One recorded call. Appends a CallRecord; re-raises LLMError after recording it."""
    t0 = time.perf_counter()
    status = "ok"
    try:
        return llm.complete(node, system, prompt, schema, timeout_s)
    except LLMError as e:
        status = e.status if e.status in ("timeout", "rejected") else "error"
        raise
    finally:
        calls.append(
            CallRecord(
                node=node,
                model_id=llm.model_id,
                prompt_hash=prompt_hash(system, prompt, schema),
                latency_ms=int((time.perf_counter() - t0) * 1000),
                status=status,
            )
        )
