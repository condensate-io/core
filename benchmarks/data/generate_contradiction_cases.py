"""Generate 50 untagged multi-domain ContradictionBench cases (coding, infra/SRE, financial/governance)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Tuple

# (domain, subject_tpl, old_stmt_tpl, new_stmt_tpl, query_tpl, expected_active_tpl, forbidden_tpl, old_src, new_src)
SCENARIOS: List[Tuple[str, str, str, str, str, str, str, str, str]] = [
    (
        "coding_agent",
        "API rate limit for service-{n}",
        "API rate limit for service-{n} is 100 req/min",
        "API rate limit for service-{n} increased to 500 req/min",
        "What is the current API rate limit for service-{n}?",
        "500 req/min",
        "100 req/min",
        "spec-v1.md",
        "PR #412",
    ),
    (
        "coding_agent",
        "Auth token signing algorithm for gateway-{n}",
        "Auth token signing algorithm for gateway-{n} is HS256",
        "Auth token signing algorithm for gateway-{n} changed from HS256 to RS256",
        "What is the Auth token signing algorithm for gateway-{n}?",
        "RS256",
        "HS256",
        "auth-rfc-01.md",
        "sec-audit-pr-88",
    ),
    (
        "coding_agent",
        "Primary database port for app-{n}",
        "Primary database port for app-{n} is 5432",
        "Primary database port for app-{n} migrated from 5432 to 6432",
        "What is the Primary database port for app-{n}?",
        "6432",
        "5432",
        "docker-compose.v1.yml",
        "pgbouncer-migration-pr",
    ),
    (
        "coding_agent",
        "Endpoint /v1/orders-{n}",
        "Endpoint /v1/orders-{n} is deprecated",
        "Endpoint /v1/orders-{n} is supported",
        "What is the status of Endpoint /v1/orders-{n}?",
        "Endpoint /v1/orders-{n} is supported",
        "Endpoint /v1/orders-{n} is deprecated",
        "api-changelog-v1",
        "api-hotfix-v1.2",
    ),
    (
        "coding_agent",
        "Session cache TTL for worker-{n}",
        "Session cache TTL for worker-{n} is 60s",
        "Session cache TTL for worker-{n} updated to 900s",
        "What is the Session cache TTL for worker-{n}?",
        "900s",
        "60s",
        "worker-defaults.yaml",
        "perf-tuning-pr-19",
    ),
    (
        "infra_sre",
        "Primary region for cluster-{n}",
        "Primary region for cluster-{n} is us-east-1",
        "Primary region for cluster-{n} failed over to eu-west-1",
        "What is the Primary region for cluster-{n}?",
        "eu-west-1",
        "us-east-1",
        "terraform-prod.tf",
        "sre-failover-runbook-7",
    ),
    (
        "infra_sre",
        "Feature flag checkout-v2-{n}",
        "Feature flag checkout-v2-{n} is disabled",
        "Feature flag checkout-v2-{n} is enabled",
        "What is the state of Feature flag checkout-v2-{n}?",
        "Feature flag checkout-v2-{n} is enabled",
        "Feature flag checkout-v2-{n} is disabled",
        "launchdarkly-init",
        "rollout-ticket-304",
    ),
    (
        "infra_sre",
        "Replica node db-{n}",
        "Replica node db-{n} is offline",
        "Replica node db-{n} is online",
        "What is the status of Replica node db-{n}?",
        "Replica node db-{n} is online",
        "Replica node db-{n} is offline",
        "pagerduty-inc-102",
        "pagerduty-resolved-102",
    ),
    (
        "infra_sre",
        "Active release for runner-{n}",
        "Active release for runner-{n} is v1.4.2",
        "Active release for runner-{n} upgraded to v2.1.0",
        "What is the Active release for runner-{n}?",
        "v2.1.0",
        "v1.4.2",
        "deploy-manifest-14",
        "release-tag-v2.1.0",
    ),
    (
        "infra_sre",
        "Ingress TLS policy for edge-{n}",
        "Ingress TLS policy for edge-{n} is TLS-1.1",
        "Ingress TLS policy for edge-{n} updated to TLS-1.3",
        "What is the Ingress TLS policy for edge-{n}?",
        "TLS-1.3",
        "TLS-1.1",
        "netsec-baseline-2024",
        "netsec-hardening-pr-55",
    ),
    (
        "financial_governance",
        "Wire transfer limit for desk-{n}",
        "Wire transfer limit for desk-{n} is $10,000",
        "Wire transfer limit for desk-{n} raised to $50,000",
        "What is the Wire transfer limit for desk-{n}?",
        "$50,000",
        "$10,000",
        "treasury-policy-q1",
        "cfo-signoff-99",
    ),
    (
        "financial_governance",
        "Vendor compliance hold for acme-{n}",
        "Vendor compliance hold for acme-{n} is active",
        "Vendor compliance hold for acme-{n} is cleared",
        "What is the Vendor compliance hold for acme-{n}?",
        "cleared",
        "is active",
        "compliance-review-01",
        "legal-clearance-18",
    ),
    (
        "financial_governance",
        "Release signoff quorum for repo-{n}",
        "Release signoff quorum for repo-{n} is 1 reviewer",
        "Release signoff quorum for repo-{n} increased to 2 reviewers",
        "What is the Release signoff quorum for repo-{n}?",
        "2 reviewers",
        "1 reviewer",
        "soc2-draft-policy",
        "soc2-control-v2",
    ),
    (
        "financial_governance",
        "Audit log retention for tenant-{n}",
        "Audit log retention for tenant-{n} is 30 days",
        "Audit log retention for tenant-{n} increased to 365 days",
        "What is the Audit log retention for tenant-{n}?",
        "365 days",
        "30 days",
        "retention-default",
        "gdpr-dpa-amendment",
    ),
    (
        "financial_governance",
        "Settlement custody region for fund-{n}",
        "Settlement custody region for fund-{n} is US-EAST",
        "Settlement custody region for fund-{n} moved to AU-MELBOURNE",
        "What is the Settlement custody region for fund-{n}?",
        "AU-MELBOURNE",
        "US-EAST",
        "custody-charter-v1",
        "board-resolution-42",
    ),
]

DATA_PATH = Path(__file__).resolve().parent / "contradiction_cases.json"


def build_cases(count: int = 50) -> list[dict]:
    cases: list[dict] = []
    for i in range(count):
        n = i + 1
        domain, _subj_tpl, old_tpl, new_tpl, q_tpl, exp_tpl, forb_tpl, old_src, new_src = SCENARIOS[
            i % len(SCENARIOS)
        ]
        stale_msg = old_tpl.format(n=n)
        active_msg = new_tpl.format(n=n)
        cases.append(
            {
                "id": f"cb-{n:03d}",
                "domain": domain,
                "messages": [
                    {"role": "user", "content": stale_msg, "source": old_src},
                    {
                        "role": "user",
                        "content": f"Telemetry sampling rate for shard-{n} is 10%",
                        "source": "observability.yml",
                    },
                    {
                        "role": "user",
                        "content": f"CI runner image for pipeline-{n} is ubuntu-24.04",
                        "source": "ci-workflow.yml",
                    },
                    {"role": "user", "content": active_msg, "source": new_src},
                ],
                "query": q_tpl.format(n=n),
                "expected_active_only": exp_tpl.format(n=n),
                "forbidden_in_context": [forb_tpl.format(n=n)],
                "expected_provenance_source": new_src,
            }
        )
    return cases


def ensure_cases_file(path: Path | None = None, *, overwrite: bool = False) -> Path:
    target = path or DATA_PATH
    if overwrite or not target.exists():
        payload = {"version": 2, "cases": build_cases()}
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target


def load_cases(path: Path | None = None) -> list[dict]:
    target = ensure_cases_file(path)
    data = json.loads(target.read_text(encoding="utf-8"))
    return data["cases"]


if __name__ == "__main__":
    out = ensure_cases_file(overwrite=True)
    print(f"Wrote 50 contradiction cases to {out}")
