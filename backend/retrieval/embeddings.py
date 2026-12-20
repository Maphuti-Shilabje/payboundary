import hashlib
import math
import re
from typing import Protocol

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "the",
        "to",
        "what",
        "when",
        "where",
        "who",
    }
)


def _stem(token: str) -> str:
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 4 and token.endswith("es"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.isdigit():
        return token[:-1]
    return token


def _hash_feature(feature: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    raw = int.from_bytes(digest, "little")
    idx = raw % dim
    sign = 1.0 if ((raw >> 32) & 1) == 0 else -1.0
    return idx, sign


class Embedder(Protocol):
    dim: int

    def embed(self, text: str) -> list[float]: ...


class LocalSemanticEmbedder:
    """Deterministic L2-normalized feature-hashed embedder (1536 dims).

    Avoids heavyweight ML runtime downloads in local/CI environments while
    preserving lexical, stemmed, and character n-gram similarity for HNSW.
    """

    def __init__(self, dim: int = 1536) -> None:
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        raw_tokens = _TOKEN_RE.findall(text.lower())
        tokens = [_stem(t) for t in raw_tokens if t not in _STOPWORDS]
        if not tokens:
            tokens = raw_tokens

        for tok in tokens:
            idx, sign = _hash_feature(f"tok:{tok}", self.dim)
            vec[idx] += sign * 2.0
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    gram = tok[i : i + 3]
                    g_idx, g_sign = _hash_feature(f"tri:{gram}", self.dim)
                    vec[g_idx] += g_sign * 0.5

        for i in range(len(tokens) - 1):
            bg = f"bg:{tokens[i]}_{tokens[i + 1]}"
            b_idx, b_sign = _hash_feature(bg, self.dim)
            vec[b_idx] += b_sign * 1.25

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0.0:
            vec = [v / norm for v in vec]
        return vec


def format_pgvector(vector: list[float]) -> str:
    """Format a float list as a pgvector literal string."""
    return "[" + ",".join(f"{v:.6f}" for v in vector) + "]"
