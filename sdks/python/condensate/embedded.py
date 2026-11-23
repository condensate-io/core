"""Zero-config embedded SQLite causal memory engine with deterministic contradiction resolution and SHA-256 provenance."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_PROJECT_ID = "00000000-0000-0000-0000-000000000000"

_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "current",
        "currently",
        "did",
        "do",
        "does",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "status",
        "that",
        "the",
        "to",
        "value",
        "was",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
    }
)

_LEADING_PREFIX_RE = re.compile(
    r"^(?:update|correction|notice|alert|decision|fact|policy|changelog)\s*:\s*",
    re.IGNORECASE,
)

_FROM_TO_RE = re.compile(
    r"^(.+?)\s+(?:has\s+)?(?:changed|updated|increased|decreased|raised|lowered|migrated|moved|switched|bumped|upgraded|downgraded|converted|transitioned)\s+from\s+.+?\s+to\s+(.+)$",
    re.IGNORECASE,
)

_STATE_VERB_RE = re.compile(
    r"^(.+?)\s+(?:is\s+now|are\s+now|was\s+updated\s+to|has\s+been\s+(?:updated|changed|set|migrated|moved)\s+to|updated\s+to|changed\s+to|increased\s+to|decreased\s+to|raised\s+to|lowered\s+to|set\s+to|migrated\s+to|moved\s+to|switched\s+to|upgraded\s+to|downgraded\s+to|failed\s+over\s+to|reassigned\s+to|remains|becomes|became|equals|is|are|was|were|=)\s+(.+)$",
    re.IGNORECASE,
)

_RELATION_VERB_RE = re.compile(
    r"^(.+?)\s+(?:now\s+)?(prefers|uses|requires|supports|enforces|runs|targets|owns|maintains|holds)\s+(.+)$",
    re.IGNORECASE,
)

_COLON_KV_RE = re.compile(r"^([^:]{2,80}?)\s*:\s+(.+)$")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _tokenize(text: str) -> List[str]:
    return [tok for tok in re.findall(r"[a-z0-9]+", text.lower()) if tok]


def _content_tokens(text: str) -> set[str]:
    return {tok for tok in _tokenize(text) if tok not in _STOP_WORDS}


def canonicalize_predicate(predicate: str) -> str:
    norm = re.sub(r"\s+", " ", predicate.strip().lower())
    state_aliases = {
        "is",
        "are",
        "was",
        "were",
        "is now",
        "are now",
        "equals",
        "=",
        "status",
        "state",
        "set to",
        "changed to",
        "updated to",
        "increased to",
        "decreased to",
        "migrated to",
        "moved to",
        "switched to",
        "failed over to",
    }
    if norm in state_aliases:
        return "is"
    return norm


def extract_assertion_triple(text: str) -> Tuple[str, str, str]:
    """Extract a canonical (subject, predicate, object) triple from natural-language text."""
    cleaned = _LEADING_PREFIX_RE.sub("", text.strip()).rstrip(".!;").strip()
    if not cleaned:
        return ("memory", "is", "")

    for pattern in (_FROM_TO_RE, _STATE_VERB_RE):
        match = pattern.match(cleaned)
        if match:
            subj, obj = match.group(1).strip(), match.group(2).strip()
            return (subj, "is", obj)

    rel_match = _RELATION_VERB_RE.match(cleaned)
    if rel_match:
        subj, verb, obj = (
            rel_match.group(1).strip(),
            rel_match.group(2).strip().lower(),
            rel_match.group(3).strip(),
        )
        return (subj, verb, obj)

    kv_match = _COLON_KV_RE.match(cleaned)
    if kv_match:
        subj, obj = kv_match.group(1).strip(), kv_match.group(2).strip()
        return (subj, "is", obj)

    return (cleaned[:80], "states", cleaned)


def compute_provenance_hash(
    parent_hash: Optional[str],
    subject: str,
    predicate: str,
    object_text: str,
    source: str,
) -> str:
    """Compute SHA-256 chain hash binding this assertion to its parent and source."""
    parent = parent_hash or "GENESIS"
    raw = f"{parent}|{subject.strip().lower()}|{canonicalize_predicate(predicate)}|{object_text.strip()}|{source}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _resolve_db_path(db_path: Optional[str]) -> str:
    resolved = db_path or os.getenv("CONDENSATE_DB_PATH")
    if not resolved:
        default_dir = Path.home() / ".condensate"
        default_dir.mkdir(parents=True, exist_ok=True)
        return str(default_dir / "memory.db")
    if resolved != ":memory:":
        Path(resolved).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        return str(Path(resolved).expanduser())
    return resolved


class EmbeddedCondensateStore:
    """SQLite-backed embedded causal graph with contradiction resolution and SHA-256 provenance."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = _resolve_db_path(db_path)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS episodic_items (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    source TEXT NOT NULL,
                    text TEXT NOT NULL,
                    metadata TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    provenance_hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS assertions (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    subject_text TEXT NOT NULL,
                    subject_norm TEXT NOT NULL,
                    predicate TEXT NOT NULL,
                    predicate_norm TEXT NOT NULL,
                    object_text TEXT NOT NULL,
                    statement TEXT NOT NULL,
                    source TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    status TEXT NOT NULL,
                    supersedes_id TEXT,
                    superseded_by TEXT,
                    provenance_hash TEXT NOT NULL,
                    parent_hash TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_assertions_lookup
                    ON assertions (project_id, subject_norm, predicate_norm, status);
                """
            )

    def add_episodic_item(
        self,
        text: str,
        source: str = "sdk",
        project_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        occurred_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        pid = str(project_id or DEFAULT_PROJECT_ID)
        item_id = str(uuid.uuid4())
        ts = occurred_at or _utc_now_iso()
        meta_json = json.dumps(metadata or {}, sort_keys=True)
        item_hash = hashlib.sha256(f"{pid}|{source}|{text}|{ts}".encode("utf-8")).hexdigest()

        with self._conn:
            self._conn.execute(
                """
                INSERT INTO episodic_items (id, project_id, source, text, metadata, occurred_at, provenance_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (item_id, pid, source, text, meta_json, ts, item_hash),
            )

        subject, predicate, obj = extract_assertion_triple(text)
        assertion = self.assert_fact(
            subject=subject,
            predicate=predicate,
            object_text=obj,
            source=source,
            confidence=1.0,
            project_id=pid,
            statement=text if predicate == "states" else None,
        )
        return {
            "id": item_id,
            "project_id": pid,
            "provenance_hash": item_hash,
            "assertion": assertion,
        }

    def assert_fact(
        self,
        subject: str,
        predicate: str,
        object_text: str,
        source: str = "sdk",
        confidence: float = 1.0,
        project_id: Optional[str] = None,
        statement: Optional[str] = None,
    ) -> Dict[str, Any]:
        pid = str(project_id or DEFAULT_PROJECT_ID)
        subj_clean = subject.strip()
        pred_clean = canonicalize_predicate(predicate)
        obj_clean = object_text.strip()
        subj_norm = subj_clean.lower()
        pred_norm = pred_clean.lower()
        rendered = statement or (
            f"{subj_clean} {pred_clean} {obj_clean}".strip() if pred_clean != "states" else obj_clean
        )
        now_iso = _utc_now_iso()

        with self._conn:
            prev_rows = self._conn.execute(
                """
                SELECT * FROM assertions
                WHERE project_id = ? AND subject_norm = ? AND predicate_norm = ? AND status = 'active'
                ORDER BY created_at DESC
                """,
                (pid, subj_norm, pred_norm),
            ).fetchall()

            # Check if an identical active fact already exists (idempotent reinforcement).
            for row in prev_rows:
                if row["object_text"].strip().lower() == obj_clean.lower():
                    return self._row_to_dict(row)

            latest_prev = prev_rows[0] if prev_rows else None
            parent_hash = latest_prev["provenance_hash"] if latest_prev else None
            supersedes_id = latest_prev["id"] if latest_prev else None
            new_id = str(uuid.uuid4())
            prov_hash = compute_provenance_hash(parent_hash, subj_clean, pred_clean, obj_clean, source)

            for prev in prev_rows:
                self._conn.execute(
                    "UPDATE assertions SET status = 'superseded', superseded_by = ? WHERE id = ?",
                    (new_id, prev["id"]),
                )

            self._conn.execute(
                """
                INSERT INTO assertions (
                    id, project_id, subject_text, subject_norm, predicate, predicate_norm,
                    object_text, statement, source, confidence, status, supersedes_id,
                    superseded_by, provenance_hash, parent_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, NULL, ?, ?, ?)
                """,
                (
                    new_id,
                    pid,
                    subj_clean,
                    subj_norm,
                    pred_clean,
                    pred_norm,
                    obj_clean,
                    rendered,
                    source,
                    float(confidence),
                    supersedes_id,
                    prov_hash,
                    parent_hash,
                    now_iso,
                ),
            )

        return {
            "id": new_id,
            "project_id": pid,
            "subject": subj_clean,
            "predicate": pred_clean,
            "object": obj_clean,
            "statement": rendered,
            "source": source,
            "confidence": float(confidence),
            "status": "active",
            "supersedes_id": supersedes_id,
            "superseded_by": None,
            "provenance_hash": prov_hash,
            "parent_hash": parent_hash,
            "created_at": now_iso,
        }

    def retrieve(
        self,
        query: str,
        project_id: Optional[str] = None,
        limit: int = 10,
    ) -> Dict[str, Any]:
        pid = str(project_id) if project_id is not None else None
        if pid is not None:
            rows = self._conn.execute(
                "SELECT * FROM assertions WHERE project_id = ? AND status = 'active' ORDER BY created_at DESC",
                (pid,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM assertions WHERE status = 'active' ORDER BY created_at DESC"
            ).fetchall()

        query_lower = query.lower()
        q_tokens = _content_tokens(query)
        scored: List[Tuple[float, sqlite3.Row]] = []
        for row in rows:
            subj_norm = row["subject_norm"]
            combined_tokens = _content_tokens(
                f"{row['subject_text']} {row['predicate']} {row['object_text']} {row['statement']}"
            )
            overlap = len(q_tokens & combined_tokens)
            subj_tokens = _content_tokens(row["subject_text"])
            subj_overlap = len(q_tokens & subj_tokens)
            phrase_bonus = 5.0 if subj_norm and subj_norm in query_lower else 0.0
            score = phrase_bonus + (2.0 * subj_overlap) + float(overlap)
            scored.append((score, row))

        scored.sort(key=lambda item: item[0], reverse=True)
        positive = [(s, r) for s, r in scored if s > 0]
        if positive:
            top_score = positive[0][0]
            threshold = top_score * 0.75 if top_score >= 3.0 else 0.0
            selected_rows = [r for s, r in positive if s >= threshold][:limit]
        else:
            selected_rows = [r for _, r in scored[:limit]]

        active_assertions = [self._row_to_dict(r) for r in selected_rows]
        superseded_assertions = self._collect_superseded_lineage(selected_rows)
        proof_envelope = self._build_proof_envelope(selected_rows, superseded_assertions)

        answer = "\n".join(a["statement"] for a in active_assertions) if active_assertions else ""
        return {
            "answer": answer,
            "context": answer,
            "strategy": "causal_graph_embedded",
            "sources": [a["source"] for a in active_assertions],
            "active_assertions": active_assertions,
            "superseded_assertions": superseded_assertions,
            "proof_envelope": proof_envelope,
        }

    def _collect_superseded_lineage(self, active_rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
        seen: set[str] = set()
        lineage: List[Dict[str, Any]] = []
        for row in active_rows:
            cursor_id = row["supersedes_id"]
            while cursor_id and cursor_id not in seen:
                seen.add(cursor_id)
                prev = self._conn.execute("SELECT * FROM assertions WHERE id = ?", (cursor_id,)).fetchone()
                if not prev:
                    break
                lineage.append(self._row_to_dict(prev))
                cursor_id = prev["supersedes_id"]
        return lineage

    def _verify_chain_node(self, row: sqlite3.Row) -> bool:
        expected = compute_provenance_hash(
            row["parent_hash"],
            row["subject_text"],
            row["predicate"],
            row["object_text"],
            row["source"],
        )
        if expected != row["provenance_hash"]:
            return False
        if row["supersedes_id"]:
            parent = self._conn.execute(
                "SELECT * FROM assertions WHERE id = ?", (row["supersedes_id"],)
            ).fetchone()
            if not parent or parent["provenance_hash"] != row["parent_hash"]:
                return False
            return self._verify_chain_node(parent)
        return True

    def _build_proof_envelope(
        self,
        active_rows: List[sqlite3.Row],
        superseded_assertions: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        verified_all = bool(active_rows) and all(self._verify_chain_node(r) for r in active_rows)
        superseded_by_id = {a["id"]: a for a in superseded_assertions}
        chain_links = []
        for r in active_rows:
            if r["supersedes_id"]:
                prev = superseded_by_id.get(r["supersedes_id"])
                chain_links.append(
                    {
                        "active_id": r["id"],
                        "active_hash": r["provenance_hash"],
                        "parent_hash": r["parent_hash"],
                        "supersedes_id": r["supersedes_id"],
                        "superseded_statement": prev["statement"] if prev else None,
                        "source": r["source"],
                    }
                )
        return {
            "verified": verified_all,
            "algorithm": "sha256-merkle-chain",
            "active_hashes": [r["provenance_hash"] for r in active_rows],
            "superseded_chain": chain_links,
        }

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "project_id": row["project_id"],
            "subject": row["subject_text"],
            "predicate": row["predicate"],
            "object": row["object_text"],
            "statement": row["statement"],
            "source": row["source"],
            "confidence": row["confidence"],
            "status": row["status"],
            "supersedes_id": row["supersedes_id"],
            "superseded_by": row["superseded_by"],
            "provenance_hash": row["provenance_hash"],
            "parent_hash": row["parent_hash"],
            "created_at": row["created_at"],
        }

    def close(self) -> None:
        self._conn.close()
