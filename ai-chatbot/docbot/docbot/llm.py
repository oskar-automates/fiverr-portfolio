"""The one place that talks to the Claude API.

The key is read from the ANTHROPIC_API_KEY environment variable (or a local .env file),
never from config.json, so it can't end up in the repository.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

log = logging.getLogger("docbot")

# USD per million tokens (input, output), Anthropic API list prices.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5": (5.00, 25.00),
    "claude-sonnet-5": (2.00, 10.00),
}

# Models that accept the server-side refusal fallback. If a request is declined by the
# safety classifier, the API retries it on another model inside the same call.
FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}


@dataclass
class Completion:
    text: str
    stop_reason: str
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""

    def cost_usd(self) -> float:
        price_in, price_out = PRICES.get(self.model, (0.0, 0.0))
        return (self.input_tokens * price_in + self.output_tokens * price_out) / 1_000_000


class LLMError(Exception):
    """The model could not be reached. The bot shows a friendly message instead."""


class ClaudeLLM:
    def __init__(self, model: str, effort: str = "low", fallbacks: bool = True, api_key: str | None = None):
        import anthropic

        self._anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
        self.model = model
        self.effort = effort
        self.fallbacks = fallbacks and model in FALLBACK_MODELS

    def complete(self, system: str, user: str, max_tokens: int = 4000) -> Completion:
        anthropic = self._anthropic
        kwargs = dict(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": self.effort},
        )
        try:
            if self.fallbacks:
                response = self.client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
                )
            else:
                response = self.client.messages.create(**kwargs)
        except anthropic.AuthenticationError as exc:
            raise LLMError("The API key was rejected. Check ANTHROPIC_API_KEY.") from exc
        except anthropic.PermissionDeniedError as exc:
            raise LLMError("The API key has no access to this model.") from exc
        except anthropic.NotFoundError as exc:
            raise LLMError(f"Model '{self.model}' was not found. Check 'model' in config.json.") from exc
        except anthropic.RateLimitError as exc:
            raise LLMError("Too many requests to the AI provider right now.") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"The AI provider returned an error ({exc.status_code}).") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError("The AI provider cannot be reached (network).") from exc

        text = "".join(block.text for block in response.content if getattr(block, "type", "") == "text")
        usage = response.usage
        return Completion(
            text=text.strip(),
            stop_reason=response.stop_reason or "",
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            model=getattr(response, "model", self.model) or self.model,
        )


def load_dotenv(folder) -> None:
    """Read KEY=value lines from folder/.env into the environment (existing values win)."""
    from pathlib import Path

    path = Path(folder) / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def make_llm(cfg: dict):
    """Return a Claude client when a key is configured, otherwise None (offline mode)."""
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        return None
    return ClaudeLLM(cfg["model"], cfg["effort"], cfg.get("server_side_fallbacks", True))
