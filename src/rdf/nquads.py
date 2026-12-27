"""Minimal N-Quads 1.1 line serialization (deterministic)."""

from __future__ import annotations

import json
from typing import Iterable, List, Optional, Tuple

Triple = Tuple[str, str, str, str]


def _escape_literal(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def iri(term: str) -> str:
    if not term or " " in term or term.startswith('"'):
        raise ValueError(f"Invalid IRI term: {term!r}")
    if term.startswith("<") and term.endswith(">"):
        return term
    return f"<{term}>"


def literal(value: str, *, datatype: Optional[str] = None) -> str:
    body = _escape_literal(value)
    if datatype:
        return f'"{body}"^^<{datatype}>'
    return f'"{body}"'


def literal_json(obj: object) -> str:
    return literal(json.dumps(obj, sort_keys=True, separators=(",", ":")), datatype="http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON")


def format_quad(s: str, p: str, o: str, g: str) -> str:
    return f"{iri(s)} {iri(p)} {o if o.startswith('"') else iri(o)} {iri(g)} ."


def serialize_quads(quads: Iterable[Triple]) -> str:
    lines: List[str] = [format_quad(*q) for q in quads]
    lines.sort()
    return "\n".join(lines) + ("\n" if lines else "")