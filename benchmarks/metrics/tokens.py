"""Token counting for LoCoMo and ContradictionBench efficiency metrics."""

from __future__ import annotations

import re

try:
    import tiktoken

    _ENCODING = tiktoken.get_encoding("cl100k_base")
except ImportError:  # pragma: no cover - zero-dependency fallback
    _ENCODING = None


def count_tokens(text: str) -> int:
    if not text:
        return 0
    if _ENCODING is not None:
        return len(_ENCODING.encode(text))
    return len(re.findall(r"\w+|[^\w\s]", text))
