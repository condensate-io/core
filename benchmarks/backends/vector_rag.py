"""Top-K cosine / TF-IDF vector RAG baseline demonstrating stale-fact context poisoning."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, List

from benchmarks.metrics.tokens import count_tokens


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class VectorRAGBackend:
    """In-memory TF-IDF cosine top-k retriever over raw ingested text chunks."""

    def __init__(self, top_k: int = 3) -> None:
        self.top_k = top_k
        self._sessions: Dict[str, List[dict]] = {}

    def reset(self, session_id: str) -> None:
        self._sessions[session_id] = []

    def add(self, session_id: str, messages: List[dict]) -> None:
        bucket = self._sessions.setdefault(session_id, [])
        for msg in messages:
            content = msg.get("content", "")
            if content:
                bucket.append({"role": msg.get("role", "user"), "content": content})

    def search(self, session_id: str, query: str) -> str:
        docs = self._sessions.get(session_id, [])
        if not docs:
            return ""

        doc_tokens = [_tokenize(d["content"]) for d in docs]
        n_docs = len(docs)
        df: Counter[str] = Counter()
        for toks in doc_tokens:
            df.update(set(toks))

        def tfidf_vec(tokens: List[str]) -> Dict[str, float]:
            tf = Counter(tokens)
            vec: Dict[str, float] = {}
            for term, count in tf.items():
                idf = math.log((n_docs + 1) / (df.get(term, 0) + 1)) + 1.0
                vec[term] = (1.0 + math.log(count)) * idf
            return vec

        def cosine(v1: Dict[str, float], v2: Dict[str, float]) -> float:
            if not v1 or not v2:
                return 0.0
            dot = sum(val * v2.get(term, 0.0) for term, val in v1.items())
            norm1 = math.sqrt(sum(val * val for val in v1.values()))
            norm2 = math.sqrt(sum(val * val for val in v2.values()))
            if norm1 == 0.0 or norm2 == 0.0:
                return 0.0
            return dot / (norm1 * norm2)

        q_vec = tfidf_vec(_tokenize(query))
        scored = [
            (cosine(q_vec, tfidf_vec(toks)), idx, docs[idx])
            for idx, toks in enumerate(doc_tokens)
        ]
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        top_docs = [doc for _, _, doc in scored[: self.top_k]]
        return "\n".join(f"{d['role']}: {d['content']}" for d in top_docs)

    def token_count(self, text: str) -> int:
        return count_tokens(text)
