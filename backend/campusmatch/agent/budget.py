"""Conservative process-local allocation for native provider requests."""

import json
import math
import os
from threading import Lock

DEFAULT_MODEL = "gpt-4.1-mini-2025-04-14"


class ProviderUnavailable(Exception):
    pass


class Budget:
    def __init__(self, settings, *, max_calls=None):
        self.ceiling = float(settings.spend_ceiling or "0")
        default_rates = ("0.4", "1.6") if settings.model == DEFAULT_MODEL else ("0", "0")
        self.input_rate = float(os.getenv("PROVIDER_INPUT_PER_MTOK") or os.getenv("LIVE_EVAL_INPUT_PER_MTOK") or default_rates[0])
        self.output_rate = float(os.getenv("PROVIDER_OUTPUT_PER_MTOK") or os.getenv("LIVE_EVAL_OUTPUT_PER_MTOK") or default_rates[1])
        if not all(
            math.isfinite(value) and value > 0
            for value in (self.ceiling, self.input_rate, self.output_rate)
        ):
            raise ValueError("Configure a positive SPEND_CEILING_USD and provider token rates.")
        self.max_calls = max_calls
        self.calls = 0
        self.spent_upper = 0.0
        self.lock = Lock()

    def reserve(self, body):
        # UTF-8 bytes plus framing allowance conservatively bound input tokens.
        tokens = len(json.dumps(body, ensure_ascii=False).encode("utf-8")) + 1024
        upper = (tokens * self.input_rate + body["max_completion_tokens"] * self.output_rate) / 1e6
        with self.lock:
            if (
                (self.max_calls is not None and self.calls >= self.max_calls)
                or self.spent_upper + upper > self.ceiling
            ):
                raise ProviderUnavailable("Assistant spending limit reached. Direct search is available.")
            self.calls += 1
            self.spent_upper += upper
