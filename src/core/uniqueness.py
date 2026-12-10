"""Local lexical similarity heuristic for checking new answers against history."""

import re
from collections.abc import Iterable

TOKEN_RE = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)


def tokens(text: str) -> list[str]:
    return TOKEN_RE.findall((text or "").lower().replace("ё", "е"))


def shingles(words: list[str], size: int = 3) -> set[tuple[str, ...]]:
    if not words:
        return set()
    if len(words) < size:
        return {tuple(words)}
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


def similarity(a: str, b: str) -> float:
    """Return a lexical similarity estimate in [0, 1]; not a semantic guarantee."""
    wa, wb = tokens(a), tokens(b)
    if not wa or not wb:
        return 0.0
    sa, sb = set(wa), set(wb)
    word_jaccard = len(sa & sb) / max(1, len(sa | sb))
    ga, gb = shingles(wa), shingles(wb)
    shingle_jaccard = len(ga & gb) / max(1, len(ga | gb))
    return round(max(word_jaccard * 0.65, shingle_jaccard), 4)


def highest_similarity(candidate: str, previous_answers: Iterable[str]) -> tuple[float, str | None]:
    best_score = 0.0
    best_text: str | None = None
    for previous in previous_answers:
        score = similarity(candidate, previous)
        if score > best_score:
            best_score, best_text = score, previous
    return best_score, best_text
