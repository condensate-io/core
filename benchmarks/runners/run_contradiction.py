"""ContradictionBench runner — compares Condensate's embedded causal graph against Vector RAG and Full-Context."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from benchmarks.backends.full_context import FullContextBackend  # noqa: E402
from benchmarks.backends.structured import StructuredMemoryBackend  # noqa: E402
from benchmarks.backends.vector_rag import VectorRAGBackend  # noqa: E402
from benchmarks.data.generate_contradiction_cases import load_cases  # noqa: E402
from benchmarks.metrics.qa import summarize_qa_results  # noqa: E402

BACKEND_LABELS = {
    "structured": "Condensate Causal Graph (Embedded)",
    "vector_rag": "Top-K Vector RAG (TF-IDF Cosine)",
    "full_context": "Full-Context Transcript",
}


def _build_backend(name: str):
    if name == "structured":
        return StructuredMemoryBackend()
    if name == "vector_rag":
        return VectorRAGBackend(top_k=3)
    if name == "full_context":
        return FullContextBackend()
    raise ValueError(f"Unknown contradiction benchmark backend: {name}")


def run_contradiction(cases_path: Path | None = None, backend_name: str = "structured") -> dict:
    cases = load_cases(cases_path)
    backend = _build_backend(backend_name)
    results: List[Dict[str, Any]] = []

    for case in cases:
        session_id = str(case["id"])
        backend.reset(session_id)
        backend.add(session_id, case["messages"])
        context = backend.search(session_id, case["query"])

        forbidden = case.get("forbidden_in_context") or []
        trap_hits = [f for f in forbidden if f.lower() in context.lower()]
        expected = case.get("expected_active_only", "")
        active_present = expected.lower() in context.lower() if expected else True

        provenance_verified = False
        if backend_name == "structured":
            res = backend.last_result(session_id) or {}
            proof = res.get("proof_envelope") or {}
            active_assertions = res.get("active_assertions") or []
            expected_src = case.get("expected_provenance_source")
            src_matches = (
                any(a.get("source") == expected_src for a in active_assertions)
                if expected_src
                else True
            )
            provenance_verified = bool(proof.get("verified")) and src_matches

        results.append(
            {
                "case_id": session_id,
                "domain": case.get("domain", "general"),
                "query": case["query"],
                "category": "contradiction",
                "memory_type": "contradiction_resolution",
                "retrieval_hit": active_present and not trap_hits,
                "active_present": active_present,
                "forbidden_leaked": bool(trap_hits),
                "provenance_verified": provenance_verified,
                "context_tokens": backend.token_count(context),
                "evidence_recall": 1.0 if active_present else 0.0,
                "question": case["query"],
                "answer": expected,
            }
        )

    total = len(cases)
    summary = summarize_qa_results(results)
    summary["backend"] = backend_name
    summary["label"] = BACKEND_LABELS.get(backend_name, backend_name)
    summary["cases"] = total
    summary["forbidden_leaks"] = sum(1 for r in results if r["forbidden_leaked"])
    summary["active_recall"] = round(sum(1 for r in results if r["active_present"]) / total, 4) if total else 0.0
    summary["stale_poisoning_rate"] = round(summary["forbidden_leaks"] / total, 4) if total else 0.0
    summary["provenance_verified_count"] = sum(1 for r in results if r["provenance_verified"])
    summary["provenance_verification_rate"] = (
        round(summary["provenance_verified_count"] / total, 4) if total else 0.0
    )
    summary["avg_context_tokens"] = (
        round(sum(r["context_tokens"] for r in results) / total, 1) if total else 0.0
    )
    return {"summary": summary, "results": results}


def run_comparison(
    cases_path: Path | None = None,
    backends: List[str] | None = None,
) -> dict:
    order = backends or ["structured", "vector_rag", "full_context"]
    reports = {name: run_contradiction(cases_path, backend_name=name) for name in order}
    return {
        "cases": next(iter(reports.values()))["summary"]["cases"] if reports else 0,
        "backends": {name: report["summary"] for name, report in reports.items()},
        "reports": reports,
    }


def format_markdown_comparison(comparison: dict) -> str:
    lines = [
        f"### ContradictionBench ({comparison['cases']} untagged multi-domain state mutations)",
        "",
        "| Memory Backend | Active Truth Accuracy | Active Recall | Stale Fact Poisoning Rate | Provenance Verified | Avg Context Tokens |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for _name, summary in comparison["backends"].items():
        acc = f"{summary['retrieval_accuracy'] * 100:.1f}%"
        recall = f"{summary['active_recall'] * 100:.1f}%"
        poison = f"{summary['stale_poisoning_rate'] * 100:.1f}%"
        prov = f"{summary['provenance_verification_rate'] * 100:.1f}%"
        toks = f"{summary['avg_context_tokens']:.1f}"
        lines.append(
            f"| **{summary['label']}** | {acc} | {recall} | {poison} | {prov} | {toks} |"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run ContradictionBench cases")
    parser.add_argument(
        "--cases",
        type=Path,
        default=None,
        help="Path to contradiction_cases.json",
    )
    parser.add_argument("--output", type=Path, default=None, help="Write JSON report")
    parser.add_argument(
        "--backend",
        default="structured",
        choices=["structured", "vector_rag", "full_context", "both", "all"],
        help="Backend or comparison mode",
    )
    parser.add_argument(
        "--compare",
        action="store_true",
        help="Compare Condensate Causal Graph vs Top-K Vector RAG and Full-Context",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit raw JSON instead of Markdown comparison table",
    )
    args = parser.parse_args()

    if args.compare or args.backend in {"both", "all"}:
        selected = (
            ["structured", "vector_rag"]
            if args.backend == "both"
            else ["structured", "vector_rag", "full_context"]
        )
        comparison = run_comparison(args.cases, backends=selected)
        if args.output:
            args.output.write_text(json.dumps(comparison, indent=2), encoding="utf-8")
        if args.json:
            print(json.dumps(comparison, indent=2))
        else:
            print(format_markdown_comparison(comparison))
        condensate_summary = comparison["backends"]["structured"]
        return (
            0
            if condensate_summary["forbidden_leaks"] == 0
            and condensate_summary["retrieval_accuracy"] == 1.0
            else 1
        )

    report = run_contradiction(args.cases, backend_name=args.backend)
    text = json.dumps(report, indent=2)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    elif args.json or args.backend == "structured":
        print(text)
    summary = report["summary"]
    passed = summary.get("retrieval_hits", 0)
    total = summary.get("total", 0)
    leaks = summary.get("forbidden_leaks", 0)
    print(
        f"[contradiction:{args.backend}] retrieval {passed}/{total}, forbidden leaks={leaks}, provenance={summary['provenance_verified_count']}/{total}",
        file=sys.stderr,
    )
    return 0 if leaks == 0 and passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
