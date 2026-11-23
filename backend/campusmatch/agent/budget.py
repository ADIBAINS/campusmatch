import json
import os
from threading import Lock

from campusmatch.agent.openai import ProviderUnavailable

DEFAULT_MODEL = "gpt-4.1-mini-2025-04-14"


class Budget:
    def __init__(self, settings, *, max_usd=None):
        self.lock = Lock()
        self.calls = 0
        self.spent_upper = 0.0
        self.max_calls = int(os.getenv("LIVE_EVAL_MAX_CALLS", "10"))
        self.max_usd = (
            float(os.getenv("LIVE_EVAL_MAX_USD", ".10")) if max_usd is None else max_usd
        )
        default_input, default_output = (
            ("0.4", "1.6") if settings.model == DEFAULT_MODEL else ("0", "0")
        )
        self.input_price = float(os.getenv("LIVE_EVAL_INPUT_PER_MTOK", default_input))
        self.output_price = float(
            os.getenv("LIVE_EVAL_OUTPUT_PER_MTOK", default_output)
        )
        if not (
            0 < self.max_calls <= 100
            and 0 < self.max_usd <= 100
            and self.input_price > 0
            and self.output_price > 0
        ):
            raise ValueError(
                "Configure positive call and spending ceilings and verified model rates"
            )

    def reserve(self, body):
        # UTF-8 byte count with protocol allowance is a conservative input token bound.
        tokens = len(json.dumps(body, ensure_ascii=False).encode()) + 1024
        upper = (
            tokens * self.input_price
            + body["max_completion_tokens"] * self.output_price
        ) / 1e6
        with self.lock:
            if (
                self.calls + 1 > self.max_calls
                or self.spent_upper + upper > self.max_usd
            ):
                raise ProviderUnavailable("Provider budget exhausted")
            self.calls += 1
            self.spent_upper += upper
