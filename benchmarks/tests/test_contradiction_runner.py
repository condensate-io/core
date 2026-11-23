"""Tests for ContradictionBench runner and comparison baselines."""

from benchmarks.data.generate_contradiction_cases import load_cases
from benchmarks.runners.run_contradiction import (
    format_markdown_comparison,
    run_comparison,
    run_contradiction,
)


def test_cases_have_no_prelabeled_status_tags():
    cases = load_cases()
    assert len(cases) == 50
    for case in cases:
        assert all("status" not in msg for msg in case["messages"])


def test_run_contradiction_smoke():
    report = run_contradiction()
    assert report["summary"]["total"] >= 1
    assert report["summary"]["forbidden_leaks"] == 0
    assert report["summary"]["retrieval_accuracy"] == 1.0
    assert report["summary"]["provenance_verification_rate"] == 1.0


def test_run_comparison_outperforms_vector_rag_and_full_context():
    comparison = run_comparison()
    condensate = comparison["backends"]["structured"]
    vector_rag = comparison["backends"]["vector_rag"]
    full_context = comparison["backends"]["full_context"]

    assert condensate["retrieval_accuracy"] == 1.0
    assert condensate["stale_poisoning_rate"] == 0.0
    assert condensate["provenance_verification_rate"] == 1.0
    assert vector_rag["stale_poisoning_rate"] > 0.5
    assert full_context["stale_poisoning_rate"] == 1.0

    table = format_markdown_comparison(comparison)
    assert "Condensate Causal Graph (Embedded)" in table
    assert "Top-K Vector RAG" in table
