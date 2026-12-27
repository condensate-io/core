"""Read-only SPARQL guard for retrieve paths."""

from __future__ import annotations

import re

_FORBIDDEN = re.compile(
    r"\b(INSERT|DELETE|LOAD|CLEAR|CREATE|DROP|ADD|MOVE|COPY)\b",
    re.IGNORECASE,
)


def assert_read_only_sparql(sparql: str) -> None:
    text = sparql.strip()
    if not text:
        raise ValueError("Empty SPARQL query")
    if text.upper().startswith("UPDATE") or ";" in text.split("\n", 1)[0].upper():
        raise ValueError("SPARQL Update is not allowed on this path")
    if _FORBIDDEN.search(text):
        raise ValueError("Forbidden SPARQL operation for read-only path")