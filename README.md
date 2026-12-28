# Condensate: Causal Memory Engine for AI Agents

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![PyPI](https://img.shields.io/pypi/v/condensate)](https://pypi.org/project/condensate/)
[![npm SDK](https://img.shields.io/npm/v/@condensate-io/sdk)](https://www.npmjs.com/package/@condensate-io/sdk)
[![npm MCP](https://img.shields.io/npm/v/@condensate-io/core)](https://www.npmjs.com/package/@condensate-io/core)

> **Standard vector memory (RAG) fails when facts change:** top-k similarity retrieves outdated facts alongside current ones, poisoning agent context. Condensate is an **Apache 2.0** causal memory engine with deterministic contradiction resolution and cryptographic provenance—built for **autonomous coding agents**, **financial/compliance workflows**, and **multi-agent pipelines** where stale memory causes real damage.

---

## 10-Line Quickstart (Zero External Dependencies)

Test contradiction resolution and SHA-256 provenance locally in under 2 minutes—**no Docker, Postgres, or Qdrant required**.

### Python (`pip install condensate`)
```python
from condensate import CondensateClient

client = CondensateClient()  # Zero-config embedded SQLite (~/.condensate/memory.db)
client.store_memory("API rate limit is 100 req/min", source="spec-v1.md")
client.store_memory("API rate limit increased to 500 req/min", source="PR #412")

res = client.retrieve("What is the API rate limit?")
print(res["answer"])                      # "API rate limit is 500 req/min"
print(res["superseded_assertions"][0])    # Invalidated "100 req/min" assertion
print(res["proof_envelope"]["verified"])  # True (SHA-256 causal provenance chain)
```

### TypeScript (`npm install @condensate-io/sdk`)
```typescript
import { CondensateClient } from "@condensate-io/sdk";

const client = new CondensateClient(); // Zero-config embedded local store
await client.storeMemory({ content: "API rate limit is 100 req/min", source: "spec-v1.md" });
await client.storeMemory({ content: "API rate limit increased to 500 req/min", source: "PR #412" });

const res = await client.retrieve("What is the API rate limit?");
console.log(res.answer);                  // "API rate limit is 500 req/min"
console.log(res.superseded_assertions);   // Invalidated "100 req/min" assertion
console.log(res.proof_envelope.verified); // true (SHA-256 causal provenance chain)
```

### Claude Code / Cursor / Windsurf (Zero-Config MCP)
Drop this into your MCP config (`claude_desktop_config.json` or `.cursor/mcp.json`). It runs out of the box on an embedded local causal graph and scales seamlessly to self-hosted Postgres + Qdrant when `CONDENSATE_URL` is set:

```json
{
  "mcpServers": {
    "condensate": {
      "command": "npx",
      "args": ["-y", "@condensate-io/core"]
    }
  }
}
```

---

## Reproducible Contradiction & Provenance Benchmark

Run the deterministic 50-case multi-domain benchmark (autonomous coding agents, infra/SRE failover, and financial/governance policy mutations over **untagged** chronological streams) with one command:

```bash
python -m benchmarks.runners.run_contradiction --compare
```

### ContradictionBench (50 untagged multi-domain state mutations)

| Memory Backend | Active Truth Accuracy | Active Recall | Stale Fact Poisoning Rate | Provenance Verified | Avg Context Tokens |
|---|---:|---:|---:|---:|---:|
| **Condensate Causal Graph (Embedded)** | **100.0%** | **100.0%** | **0.0%** | **100.0%** | **10.2** |
| **Top-K Vector RAG (TF-IDF Cosine)** | 0.0% | 100.0% | 100.0% | 0.0% | 37.7 |
| **Full-Context Transcript** | 0.0% | 100.0% | 100.0% | 0.0% | 52.6 |

*Why Top-K Vector RAG scores 0% Active Truth Accuracy:* both `"API rate limit is 100 req/min"` and `"API rate limit increased to 500 req/min"` share near-identical vector similarity to `"What is the current API rate limit?"`, so vector retrieval injects both into context and leaves the LLM guessing. Condensate resolves the supersession edge at write time and returns only the verified active truth plus its SHA-256 provenance chain.

For full long-horizon LoCoMo-10 evaluation (10 conversations, 1,986 questions), see [`benchmarks/README.md`](benchmarks/README.md).

**Canonical LoCoMo-10 numbers in this repo:** the July 2026 comparative run reports **85.7%** retrieval accuracy at **~2,329 tokens/question** — see [`benchmarks/results/locomo10_comparative_report.html`](benchmarks/results/locomo10_comparative_report.html) and [`benchmarks/results/locomo10_comparative_report.md`](benchmarks/results/locomo10_comparative_report.md). [condensate.io](https://condensate.io) may cite a different fair-run snapshot (e.g. **83.6%** at **~1,647** tokens/question, June 2026); treat that as marketing summary and this repo’s published reports as the reproducible source of truth.

---

## Installation & All SDKs

| SDK | Install | Package Docs |
|---|---|---|
| Python | `pip install condensate` | [sdks/python](sdks/python/README.md) |
| TypeScript | `npm install @condensate-io/sdk` | [sdks/ts](sdks/ts/README.md) |
| MCP Bridge | `npx -y @condensate-io/core` | [sdks/mcp-bridge](sdks/mcp-bridge/README.md) |
| Rust | `cargo add condensate` | [sdks/rust](sdks/rust/README.md) |
| Go | `go get github.com/condensate/condensate-go-sdk` | [sdks/go](sdks/go/README.md) |

---

## Production Self-Hosting (Postgres + Qdrant + Ollama)

When moving from embedded local prototyping to multi-agent team / production workloads, launch the full Docker stack:

### Prerequisites
- Docker & Docker Compose
- Python 3.11+

```bash
git clone https://github.com/condensate-io/core
cd core
cp .env.example .env
./start.sh
```

This starts:
- **Condensate Core API** on `http://localhost:8000`
- **Admin Dashboard** on `http://localhost:3010`
- **Qdrant** (vector store) on `http://localhost:6333`
- **Ollama** (local LLM) on `http://localhost:11434`

Open [http://localhost:3010](http://localhost:3010) → **API Keys** → **Create Key**, then connect any SDK or MCP host with `CONDENSATE_URL=http://localhost:8000` and `CONDENSATE_API_KEY=sk-...`. (For lightweight local server testing without Docker Postgres, `src/db/session.py` also supports `DATABASE_URL=sqlite:///...` and `QDRANT_PATH=...` or `QDRANT_URL=:memory:`.)

---

## Architecture

```
Raw Input (Chat / Docs / API)
        │
        ▼
   [Ingress Agent]  ──── stores EpisodicItem + vector embedding
        │
        ▼
   [Condenser]      ──── NER → LLM Extraction → Entity Canonicalization
        │                → Assertion Consolidation → Edge Synthesis
        ▼
   [Synapse Engine] ──── Multi-Signal Scoring → Cluster Detection
        │                → LLM High-Fidelity Consolidation
        ▼
   [Knowledge Graph] ─── Entities, Assertions, Relations (Embedded SQLite / Postgres)
        │
        ▼
   [Memory Router]  ──── Vector search + Graph traversal + Hebbian updates
        │
        ▼
   [MCP / API]      ──── Agents, SDKs, Admin Dashboard
```

All environment variables, Docker Compose overrides, and runtime JSON config files (`llm_config.json`, `system_config.json`) are documented in **[docs/configuration.md](docs/configuration.md)**.

---

## Running Tests

```bash
# Zero-dependency embedded SDK & contradiction benchmark tests
pytest sdks/python/tests benchmarks/tests

# Full Docker test suite (Python, TS, Go, MCP Bridge)
./run_tests.sh
```

---

## Releasing

Releases are triggered by pushing a version tag:

```bash
git tag v1.2.3
git push origin v1.2.3
```

This triggers the GitHub Actions release workflow which builds Rust binaries and publishes `condensate` (PyPI & crates.io), `@condensate-io/sdk` (npm), and `@condensate-io/core` (npm).

### Required GitHub Secrets

| Secret | Description |
|---|---|
| `NPM_TOKEN` | npm Automation token (`npm token create --type=automation`) |
| `PYPI_API_TOKEN` | PyPI API token (starts with `pypi-`) |
| `CARGO_REGISTRY_TOKEN` | crates.io API token |
| `GITHUB_TOKEN` | Injected automatically by GitHub Actions |

---

## Documentation Index

### Operations
- [Configuration](docs/configuration.md)
- [RDF + SPARQL implementation plan](rfcs/0004-implementation-plan.md)
- [RDF + SPARQL implementation tracker](rfcs/0004-implementation-tracker.md)
- [SPARQL examples for agents](rfcs/0004-sparql-examples.md)

### Governance & Standards
- [Governance](GOVERNANCE.md)
- [Contributing](CONTRIBUTING.md)
- [Versioning](VERSIONING.md)
- [Security](SECURITY.md)

### Core Specifications
- [Memory Schema](spec/memory-schema.md)
- [Cognitive Provenance](spec/cognitive-provenance.md)
- [Capability Contract](spec/capability-contract.md)
- [Replay Semantics](spec/replay-semantics.md)
- [RDF Vocabulary](spec/rdf-vocabulary.md)

### Reference Architecture
- [Agent Operating Model](reference-architecture/agent-operating-model.mermaid)
- [Cognitive Provenance Flow](reference-architecture/cognitive-provenance-flow.mermaid)
- [Threat Model](reference-architecture/threat-model.md)

### RFCs
- [0001: Strict Memory Schema](rfcs/0001-memory-schema.md)
- [0002: Proof Envelope](rfcs/0002-proof-envelope.md)
- [0003: Taint Model](rfcs/0003-taint-model.md)
- [0004: RDF + SPARQL Graph Store and Incremental Ingest](rfcs/0004-rdf-sparql-incremental-ingest.md)

---

## Ecosystem

Condensate works with any OpenAI-compatible LLM provider and any MCP-compatible agent:

- **Model Providers**: OpenAI, Anthropic, Azure OpenAI, Google Gemini, Mistral
- **Local Inference**: Ollama, LM Studio, LocalAI
- **Agent Frameworks**: LangChain, LlamaIndex, AutoGen, CrewAI
- **Agent Hosts**: Claude Desktop, Cursor, Windsurf, Codeium

---

## License (Open-Core Split)

Condensate follows a clear **Open-Core** model so developers can ship core memory infrastructure in production with zero legal friction:

| Project | Role | License |
|---|---|---|
| **Condensate Core (`condensate-io/core`)** & all SDKs / MCP Server | Causal memory graph, contradiction resolution, SHA-256 provenance, MCP bridge | **[Apache 2.0](LICENSE)** |
| **TurboQuant Qdrant (`condensate-io/qdrant`)** | Extreme quantization & SIMD FastScan vector retrieval | **Apache 2.0** |
| **Verified Agentic Development (`condensate-io/verified-agentic-development`)** | Enterprise governance, two-person release gates, multi-client control plane | **BSL 1.1** ([support@condensate.io](mailto:support@condensate.io)) |

Condensate Core is licensed under the **Apache License, Version 2.0**. See [`LICENSE`](LICENSE) for full terms.
