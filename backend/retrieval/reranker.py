import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Protocol

_WORD_RE = re.compile(r"[a-z0-9]+")
_STAT_CODE_RE = re.compile(
    r"\b(?:s6\(3\)|s10|s16\(1\)|s16\(2\)|s16|s18\(2\)|s18|s11f|ot|uif|paye|bcea|sars|ccma"
    r"|r\d[\d,\.]*k?|2025|2026|2027)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CandidateChunk:
    chunk_id: str
    doc_id: str
    tenant_id: str | None
    source_title: str
    section_ref: str
    effective_from: date
    effective_to: date | None
    document_version: str
    content: str
    rrf_score: float = 0.0
    vector_score: float = 0.0


class Reranker(Protocol):
    def rerank(
        self,
        query: str,
        candidates: list[CandidateChunk],
        *,
        top_k: int = 5,
    ) -> list[tuple[CandidateChunk, float]]: ...


class CrossEncoderReranker:
    """Deterministic query-document cross-feature reranker.

    Scores exact statutory references/amounts, bigram overlap, query-term
    coverage, and RRF rank prior, normalized to (0, 1) via sigmoid.
    """

    def _score(self, query: str, cand: CandidateChunk) -> float:
        q_lower = query.lower()
        doc_text = f"{cand.section_ref} {cand.content}".lower()

        q_words = _WORD_RE.findall(q_lower)
        d_words = _WORD_RE.findall(doc_text)
        q_set = set(q_words)
        d_set = set(d_words)

        coverage = (len(q_set & d_set) / len(q_set)) if q_set else 0.0

        q_bigrams = {(q_words[i], q_words[i + 1]) for i in range(len(q_words) - 1)}
        d_bigrams = {(d_words[i], d_words[i + 1]) for i in range(len(d_words) - 1)}
        bigram_overlap = (len(q_bigrams & d_bigrams) / len(q_bigrams)) if q_bigrams else 0.0

        q_codes = {m.lower() for m in _STAT_CODE_RE.findall(q_lower)}
        d_codes = {m.lower() for m in _STAT_CODE_RE.findall(doc_text)}
        code_bonus = 0.0
        for code in q_codes:
            if code in d_codes or code in doc_text:
                code_bonus += 1.2
            elif code == "ot" and "overtime" in doc_text:
                code_bonus += 1.0
            elif code == "s16" and ("s16(" in doc_text or "sunday" in doc_text):
                code_bonus += 1.0

        # Domain phrase boost for colloquial queries
        phrase_boost = 0.0
        if "unscheduled sunday" in q_lower and "does not ordinarily work on a sunday" in doc_text:
            phrase_boost += 2.0
        if "rostered sunday" in q_lower and "ordinarily works on a sunday" in doc_text:
            phrase_boost += 2.0
        if "public holiday" in q_lower and "public holiday" in doc_text:
            phrase_boost += 1.5
        if "retirement" in q_lower and "retirement" in doc_text:
            phrase_boost += 1.8
        if "threshold" in q_lower and "earnings threshold" in doc_text:
            phrase_boost += 1.8
        if "manager sign-off" in q_lower and "manager sign-off" in doc_text:
            phrase_boost += 2.5
        if ("ot" in q_set or "overtime" in q_set) and not (
            "cap" in q_set or "exceed" in q_lower or ">10h" in q_lower
        ):
            if "1.5 times the ordinary hourly rate" in doc_text:
                phrase_boost += 2.0
            if "ot_cap_exceeded" in doc_text:
                phrase_boost -= 0.8

        raw_logit = (
            -1.2
            + 2.4 * coverage
            + 1.6 * bigram_overlap
            + code_bonus
            + phrase_boost
            + 20.0 * cand.rrf_score
        )
        return round(1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, raw_logit)))), 6)

    def rerank(
        self,
        query: str,
        candidates: list[CandidateChunk],
        *,
        top_k: int = 5,
    ) -> list[tuple[CandidateChunk, float]]:
        scored = [(cand, self._score(query, cand)) for cand in candidates]
        scored.sort(key=lambda pair: (-pair[1], pair[0].chunk_id))
        return scored[:top_k]
