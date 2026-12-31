"""Retrieval memory over past email cases (RAG).

Production version: each past thread is summarised by an LLM into question/answer
pairs, embedded (for example with Amazon Titan Text Embeddings) and stored in a
vector index (for example Amazon S3 Vectors). This demo uses a dependency-free
bag-of-words cosine similarity so it runs anywhere.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "sample_data"


def _vec(text: str) -> Counter:
    return Counter(re.findall(r"[a-z0-9]+", text.lower()))


def _cos(a: Counter, b: Counter) -> float:
    dot = sum(a[t] * b[t] for t in a)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


class CaseMemory:
    def __init__(self, path: Path = DATA / "past_cases.json"):
        self.cases = json.loads(path.read_text())
        self._vecs = [_vec(c["question"] + " " + c["answer"]) for c in self.cases]

    def search(self, query: str, k: int = 2) -> list[dict]:
        q = _vec(query)
        ranked = sorted(zip(self.cases, self._vecs), key=lambda cv: _cos(q, cv[1]), reverse=True)
        return [c for c, _ in ranked[:k]]
