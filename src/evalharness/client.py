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
    def __init__(self, api_key: str, model: str, max_tokens: int = 1024):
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
