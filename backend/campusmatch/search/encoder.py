from functools import lru_cache
from math import isfinite, sqrt
from threading import Lock

from campusmatch.settings import DIMENSIONS, EMBEDDING_MODEL, EMBEDDING_REVISION


class EncoderUnavailable(Exception):
    pass


def checked(vector):
    values = [float(value) for value in vector]
    if len(values) != DIMENSIONS or not all(map(isfinite, values)) or not any(values):
        raise ValueError(f"Expected a finite, non-zero {DIMENSIONS}-dimensional vector")
    return values


def passage(title, text, skills):
    return f"{title}\n{'. '.join(skills)}\n{text}"


class SentenceEncoder:
    def __init__(self, cache, fetch):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(
            EMBEDDING_MODEL,
            revision=EMBEDDING_REVISION,
            cache_folder=cache,
            device="cpu",
            local_files_only=not fetch,
            trust_remote_code=False,
        )
        if self.model.get_sentence_embedding_dimension() != DIMENSIONS:
            raise ValueError("Pinned embedding model reported unexpected dimensions")
        self.lock = Lock()
        self.encode("CampusMatch startup check")

    def encode(self, text):
        with self.lock:
            return checked(
                self.model.encode(
                    text, normalize_embeddings=True, show_progress_bar=False
                )
            )


@lru_cache(maxsize=4)
def local_encoder(cache):
    try:
        return SentenceEncoder(cache, fetch=False)
    except (ImportError, OSError, RuntimeError, ValueError):
        return None


def make_query_vector(settings, query, encoder=None):
    if not query.strip():
        return None
    try:
        encoder = encoder or (
            local_encoder(settings.model_cache)
            if settings.embedding_mode == "local"
            else None
        )
        return checked(encoder.encode(query)) if encoder else None
    except (ValueError, RuntimeError, OSError):
        return None


def cosine_distance(left, right):
    numerator = sum(x * y for x, y in zip(left, right, strict=True))
    norm = sqrt(sum(x * x for x in left) * sum(y * y for y in right))
    return 1 - numerator / norm if norm else 1.0
