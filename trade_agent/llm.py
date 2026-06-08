from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from .models import Decision, MarketBar
from .prompts import SYSTEM_PROMPT


class LlmError(RuntimeError):
    pass


@dataclass(frozen=True)
class OllamaClient:
    model: str = "llama3.1:8b"
    url: str = "http://localhost:11434/api/chat"
    timeout_seconds: float = 30.0

    def decide(self, prompt: str) -> Decision:
        content = self.chat_text(prompt=prompt, system_prompt=SYSTEM_PROMPT, temperature=0.1)
        return Decision.from_json_text(content)

    def chat_text(
        self,
        *,
        prompt: str,
        system_prompt: str,
        temperature: float = 0.1,
    ) -> str:
        payload = {
            "model": self.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "options": {"temperature": temperature},
        }
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise LlmError(f"failed to call local LLM: {exc}") from exc

        content = body.get("message", {}).get("content", "")
        if not content:
            raise LlmError("local LLM returned an empty response")
        return str(content)


class MockLlmClient:
    """Deterministic local substitute for tests and first-run demos."""

    def decide_from_market(
        self,
        *,
        bar: MarketBar,
        recent_closes: list[float],
        position_quantity: int,
    ) -> Decision:
        if len(recent_closes) < 5:
            return Decision("HOLD", 0, 0.7, "not enough history")

        window = recent_closes[-5:]
        average = sum(window) / len(window)
        if bar.close > average * 1.005:
            return Decision("BUY", 1, 0.62, "short trend is positive")
        if position_quantity > 0 and bar.close < average * 0.995:
            return Decision("SELL", 1, 0.62, "short trend weakened")
        return Decision("HOLD", 0, 0.65, "no clear edge")
