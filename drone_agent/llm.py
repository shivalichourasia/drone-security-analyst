"""Optional LLM backend for open-ended follow-up questions. The prototype works fully offline without it."""
from __future__ import annotations

import os
from typing import Protocol


class LLM(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class AnthropicLLM:
    """Uses the Anthropic Messages API. Needs `pip install anthropic` and ANTHROPIC_API_KEY."""

    def __init__(self, model: str | None = None):
        import anthropic  # imported lazily so the core project has zero hard dependencies
        self.client = anthropic.Anthropic()
        self.model = model or os.getenv("DRONE_LLM_MODEL", "claude-sonnet-5-5")

    def complete(self, system: str, user: str) -> str:
        msg = self.client.messages.create(model=self.model, max_tokens=500, system=system,
                                          messages=[{"role": "user", "content": user}])
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
