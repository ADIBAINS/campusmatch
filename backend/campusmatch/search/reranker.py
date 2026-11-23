from functools import lru_cache
from math import isfinite
from threading import Lock

from campusmatch.search.encoder import passage

MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
REVISION = "c5ee24cb16019beea0893ab7796b1df96625c6b8"
MODEL_KEY = f"{MODEL}@{REVISION}"
CANDIDATES = 20


class CrossReranker:
    def __init__(self, cache, fetch=False):
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(
            MODEL,
            revision=REVISION,
            cache_folder=cache,
            device="cpu",
            local_files_only=not fetch,
            trust_remote_code=False,
            max_length=256,
            model_kwargs={"use_safetensors": True},
        )
        self.lock = Lock()
        self.score(
            "internship",
            [{"title": "Backend Intern", "text": "Build APIs.", "search_aliases": ""}],
        )

    def score(self, query, rows):
        pairs = [
            (query, passage(row["title"], row["text"], row["search_aliases"].split()))
            for row in rows
        ]
        with self.lock:
            scores = [
                float(score)
                for score in self.model.predict(pairs, show_progress_bar=False)
            ]
        if len(scores) != len(rows) or not all(map(isfinite, scores)):
            raise ValueError("Cross-encoder returned invalid scores")
        return scores


@lru_cache(maxsize=4)
def local_reranker(cache):
    try:
        return CrossReranker(cache)
    except (ImportError, OSError, RuntimeError, ValueError):
        return None


def rerank_candidates(query, rows, scorer):
    candidates, tail = rows[:CANDIDATES], rows[CANDIDATES:]
    if not candidates:
        return rows, {}
    scores = {
        row["id"]: score
        for row, score in zip(candidates, scorer.score(query, candidates), strict=True)
    }
    return sorted(
        candidates, key=lambda row: (-scores[row["id"]], row["id"])
    ) + tail, scores
