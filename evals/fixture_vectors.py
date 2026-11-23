"""Deterministic mechanics-only vectors. These are not encoder quality evidence."""

import hashlib
import re

from campusmatch.settings import DIMENSIONS

KEY = "fixture-hash-v1"


class FixtureEncoder:
    def encode(self, text):
        result = [0.0] * DIMENSIONS
        result[-1] = 0.01
        for word in re.findall(r"[a-z][a-z0-9]+", text.casefold()):
            key = {
                "golang": "go",
                "apis": "api",
                "postgres": "postgresql",
                "internships": "internship",
            }.get(word, word)
            result[
                int.from_bytes(
                    hashlib.blake2s(key.encode(), digest_size=4).digest(), "big"
                )
                % (DIMENSIONS - 1)
            ] += 1
        return result
