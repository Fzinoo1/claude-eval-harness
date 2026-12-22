"""Thin wrapper around the Anthropic SDK. The API key is never logged or returned."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from .prompts import ANSWER_TOOL

KEY_RE = re.compile(r"sk-ant-[A-Za-z0-9_\-]+")


def read_key(key_file: str | None) -> str:
    if key_file:
        match = KEY_RE.search(Path(key_file).expanduser().read_text(encoding="utf-8", errors="ignore"))
        if not match:
            raise SystemExit("No Anthropic API key found in the key file.")
        return match.group(0)
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise SystemExit("Set ANTHROPIC_API_KEY or pass --key-file.")
    return key


class ClaudeClient:
    def __init__(self, api_key: str, model: str, max_tokens: int = 4096):
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key, max_retries=2, timeout=90)
        self.model = model
        self.max_tokens = max_tokens

    def list_models(self) -> list[str]:
        return [m.id for m in self._client.models.list(limit=50).data]

    def ask(self, system: str, question: str) -> dict:
        """Return {"output": dict|None, "usage": {...}, "error": str|None}."""
        last_error = None
        for attempt in range(3):
            try:
                started = time.time()
                msg = self._client.messages.create(
                    model=self.model,
                    max_tokens=self.max_tokens,
                    system=system,
                    tools=[ANSWER_TOOL],
                    tool_choice={"type": "tool", "name": ANSWER_TOOL["name"]},
                    messages=[{"role": "user", "content": question}],
                )
                output = next((b.input for b in msg.content if b.type == "tool_use"), None)
                return {
                    "output": output,
                    "usage": {"input_tokens": msg.usage.input_tokens, "output_tokens": msg.usage.output_tokens},
                    "seconds": round(time.time() - started, 2),
                    "error": None,
                }
            except Exception as exc:  # noqa: BLE001 - record and retry
                last_error = f"{type(exc).__name__}: {str(exc)[:200]}"
                last_error = KEY_RE.sub("[key]", last_error)
                time.sleep(2 * (attempt + 1))
        return {"output": None, "usage": {"input_tokens": 0, "output_tokens": 0}, "seconds": 0, "error": last_error}


class RecordedClient:
    """Scores answers that were collected outside this process (see docs/make-relay.md).

    The file holds, per prompt, the model's structured outputs plus two checksums made
    where the call was made: one of the system prompt that was sent and one of each answer.
    Both are re-checked here, so a prompt that drifted or an answer altered in transit
    fails loudly instead of being scored.
    """

    def __init__(self, recorded: dict, cases):
        import hashlib
        import json

        self._md5 = lambda text: hashlib.md5(text.encode("utf-8")).hexdigest()
        self._json = json
        self._recorded = recorded
        self._by_question = {c.question: c.id for c in cases}
        self.model = recorded.get("model", "recorded")

    def ask(self, system: str, question: str) -> dict:
        empty = {"input_tokens": 0, "output_tokens": 0}
        expected = self._md5(self._json.dumps(system, ensure_ascii=False))
        if self._recorded.get("system_md5") != expected:
            return {"output": None, "usage": empty, "seconds": 0, "error": "Recorded run used a different system prompt"}
        row = self._recorded["results"].get(self._by_question[question])
        if row is None:
            return {"output": None, "usage": empty, "seconds": 0, "error": "No recorded answer for this case"}
        output = row.get("output")
        if isinstance(output, dict) and self._md5(str(output.get("answer", ""))) != row.get("answer_md5"):
            return {"output": None, "usage": empty, "seconds": 0, "error": "Answer checksum mismatch"}
        usage = {"input_tokens": row.get("input_tokens", 0), "output_tokens": row.get("output_tokens", 0)}
        return {"output": output, "usage": usage, "seconds": 0, "error": None}
