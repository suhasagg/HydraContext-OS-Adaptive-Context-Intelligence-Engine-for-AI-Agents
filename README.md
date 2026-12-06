
# HydraContext OS

**Adaptive Context Intelligence Engine for AI Agents — built around HydraDB.**

![HydraContext system architecture](docs/images/architecture.svg)

Rust-based HydraDB storage · Python context gateway · GraphRAG · Temporal evidence · MCP · Feedback-driven retrieval

> Independent research and production-oriented reference implementation, not affiliated with HydraDB. Live database compatibility, model savings, CI success and production readiness require validation. No performance results are claimed.

## Why HydraContext OS?

AI agents increasingly need structured, durable knowledge rather than ever-growing prompts. HydraDB provides graph storage, snapshot-consistent queries and object-storage-based architecture. HydraContext sits above the database: it turns a bounded, authorized graph neighborhood into a compact, traceable LLM context. Unlike a generic graph database wrapper, it separates retrieval semantics, ranking, temporal filtering, contradiction handling, token allocation and feedback into inspectable stages.

The goal is better task relevance and lower unnecessary prompt consumption while preserving provenance. A fixed token budget is enforced on message content, but actual inference billing and cache savings must be measured with provider telemetry.

## Contents

- [Architecture](#architecture)
- [Implemented capabilities](#implemented-capabilities)
- [Adaptive GraphRAG](#adaptive-graphrag)
- [Context compilation](#context-compilation)
- [Learning and prefetch](#learning-and-prefetch)
- [Quick start](#quick-start)
- [API](#api)
- [MCP integration](#mcp-integration)
- [Evaluation](#evaluation)
- [Deployment and security](#deployment-and-security)
- [Animated diagrams](#animated-diagrams)
- [Roadmap](#roadmap)

## Architecture

One request enters the gateway with a root ID, question, hop depth (or opt-in policy), consistency and token budget. A fixed parameterized HydraDB query returns typed rows and snapshot metadata. The gateway filters by application validity, ranks candidates and compiles an evidence envelope. Optional LLM generation is isolated from database access: the LLM receives no graph mutation tool, credentials or arbitrary query capability.

![Bounded graph retrieval pipeline](docs/images/retrieval.svg)

See [system design](docs/DESIGN.md) for data-plane and control-plane decisions, resource bounds, trust model and failure behavior.

## Implemented capabilities

| Capability | Implementation |
| --- | --- |
| HydraDB integration | Documented HTTP API adapter, typed cells, fixed query templates; live validation pending |
| Adaptive GraphRAG | 1–3 hop depth, 128-candidate cap, BM25 ranking |
| Semantic reranking | Optional OpenAI-compatible embeddings and reciprocal rank fusion |
| Temporal evidence | Timezone-aware application validity filter |
| Contradictions | Explicit claim-key/value alternatives; group-aware context packing |
| Context compiler | Stable system prefix, deduplication, token budget, provenance |
| KV-cache-aware context | Stable prefix hash and provider cached-token telemetry, not direct KV management |
| Predictive prefetch | Bounded session transition learning; stale mode only |
| Collective memory | Shared configured graph for authorized agents in one trust domain; no per-agent ACLs |
| Feedback learning | SQLite WAL, idempotent feedback, opt-in UCB depth selection |
| Consistency | Strong, causal with bookmark, bounded-stale candidate cache |
| LLM integration | Optional server-configured OpenAI-compatible text completion |
| MCP | Stdio tool for context compilation |
| Evaluation | Live fixture evaluation and raw JSON results |
| Observability | Compile histogram, success counters, policy statistics |
| Deployment | Docker, single-replica Kubernetes example, CI |
| Causal inference | Not implemented; links are application-defined, not proof of causality |
| Multi-tenant document ACL | Not implemented; deploy separate trust domains |
| Measured savings and live validation | Pending successful runs |

## Adaptive GraphRAG

The upstream query uses typed directed CONTEXT_LINK edges and an explicit maximum path length. Its candidate limit is 128 and results are sorted by ID before ranking; this can omit relevant candidates in large neighborhoods. No vector index or exhaustive semantic search is claimed. Optional semantic reranking sends the top 32 lexical candidates to a configured embedding provider, combines rank lists using reciprocal rank fusion and keeps the remaining lexical candidates.

### Temporal knowledge

![Temporal validity filter](docs/images/temporal.svg)

Evidence has optional valid_from and valid_to values. The active interval is inclusive at the start and exclusive at the end. The request as_of is timezone-aware. Filtering uses the properties in the currently retrieved snapshot; it is not historical database time travel.

### Contradiction detection

![Explicit structured claim conflicts](docs/images/conflict.svg)

Nodes with the same claim_key and distinct claim_value values form a conflict group. The compiler attempts to preserve all alternatives together if budget allows. It reports detected and omitted conflict counts. This mechanism does not infer contradictions in arbitrary prose or validate the truth of a claim.

## Context compilation

![Token-budgeted evidence compiler](docs/images/compiler.svg)

The compiler uses the configured model tokenizer, fixed trusted system prefix, JSON evidence envelope, stable ordering, source IDs and deterministic duplicate detection. Evidence is explicitly untrusted. It does not execute source instructions. Content-token accounting excludes provider message framing and completion tokens; reserve additional headroom for the actual model.

### KV-cache-aware context

![Stable prefix and provider cache telemetry](docs/images/kv.svg)

The system prefix is hashed and stable across requests. A provider supporting prefix caching may reuse it subject to its minimum prefix length, routing and cache policy. Generation reports provider usage and cached prompt tokens when available; missing metadata is unknown rather than zero. No direct access to model KV state is assumed.

## Learning and prefetch

![Opt-in feedback-based depth selection](docs/images/learning.svg)

A bounded three-arm UCB policy learns from idempotent evaluator feedback. Reward combines helpfulness with a capped latency penalty. AUTO_TUNE defaults to false, fixing depth 2 unless a caller specifies another depth. Explicit hops override the policy. This is online retrieval policy selection, not recursive source-code modification. Restrict feedback to trusted evaluators.

![Predictive session transition prefetch](docs/images/prefetch.svg)

Stale-tolerant requests with a session ID can opt into transition prediction. After repeated successors, at most two background tasks warm a bounded process-local cache. Prefetch never changes strong-read behavior. TTL is measured from local insertion; other writers may modify graph state.

### Read consistency

![Strong, causal and bounded-stale retrieval](docs/images/consistency.svg)

Strong always forwards HydraDB strong consistency. Causal always forwards a causal read and optional singular bookmark. Bounded-stale explicitly accepts a cached candidate set within local TTL. Ranking and temporal filtering are repeated per request. Returned snapshot metadata is original upstream metadata; cache hits are not new database reads.

## Graph schema

| Node or edge field | Meaning |
| --- | --- |
| id | Application-supplied integer identity |
| text | Evidence content, treated as untrusted |
| source | Required provenance label or URI |
| valid_from / valid_to | Optional ISO 8601 validity bounds |
| claim_key / claim_value | Optional structured contradiction metadata |
| CONTEXT_LINK | Directed application-defined graph connection |

A root can be an ordinary node. Nodes reached through bounded CONTEXT_LINK walks become candidates. A link does not itself establish causality. The fixture uses labeled vertex batches and idempotent edge batches based on HydraDB's documented dialect.

## Quick start

1. Start a dedicated HydraDB local instance using the [upstream Docker instructions](https://github.com/hydra-db/hydradb#run-with-docker).
2. Configure credentials and run the gateway.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev,mcp]'
cp .env.example .env
# Edit credentials and graph scope; use a dedicated fixture graph.
set -a; source .env; set +a
python bench/seed.py --confirm-dedicated-graph
uvicorn hydracontext.api:app --host 127.0.0.1 --port 8080
```

From another terminal:

```bash
set -a; source .env; set +a
curl -fsS http://127.0.0.1:8080/v1/context \
  -H "Authorization: Bearer $CONTEXT_API_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"root":1000000,"question":"Which cache is used?","hops":2,"budget":2048}'
```

The fixture must not be seeded in production. Configure LLM_URL as a bare HTTPS origin, LLM_TOKEN and LLM_MODEL only if authorized to transmit selected graph text to that provider. Set EMBEDDING_MODEL to opt into semantic reranking per request. TOKENIZER_MODEL must be supported by tiktoken.

## API

| Endpoint | Purpose | Auth |
| --- | --- | --- |
| GET /healthz | Process health | No |
| GET /readyz | Upstream public connectivity | No |
| POST /v1/context | Retrieve and compile graph evidence | Bearer |
| POST /v1/generate | Compile then optionally call provider | Bearer |
| POST /v1/feedback | Idempotent evaluation feedback | Bearer |
| GET /v1/policy | Feedback statistics | Bearer |
| GET /metrics | Prometheus exposition | Bearer |

Context request example:

```json
{"root":1000000,"question":"What depends on HydraDB?","budget":2048,"hops":2,"consistency":"strong","as_of":"2026-01-01T00:00:00Z","semantic":false}
```

Response includes messages, context ID, selected evidence IDs and sources, detected and omitted conflict counts, exact content-token count, selected hops, cache source/age, original snapshot metadata and temporal exclusions. No raw graph query is accepted. Generation accepts a nested context object and max_output_tokens. Numeric citation IDs are checked against selected evidence; citation checking does not establish factual entailment.

Feedback example:

```json
{"context_id":"replace-with-returned-32-hex-id","helpful":true,"latency_ms":120}
```

## MCP integration

![MCP stdio integration](docs/images/mcp.svg)

Install the optional MCP dependencies and configure a trusted local launcher:

```json
{"mcpServers":{"hydracontext":{"command":"python","args":["-m","hydracontext.mcp_server"],"env":{"CONTEXT_URL":"http://127.0.0.1:8080","CONTEXT_API_TOKEN":"<inject-secret>"}}}}
```

Use the installed environment's Python executable. The tool exposes compile_graph_context, not arbitrary Cypher or mutations. Treat its evidence response as untrusted data.

## Evaluation

![Live evaluation and reproducibility workflow](docs/images/evaluation.svg)

```bash
pytest -q
export CONTEXT_URL=http://127.0.0.1:8080
python bench/evaluate.py --cases bench/cases.jsonl --budget 2048
```

The evaluation compares depths 1, 2 and 3 on the same dedicated fixture and writes raw JSON for evidence recall, precision, content tokens, latency and conflict counts. It is not an end-to-end answer-quality benchmark or a proof of inference savings. Run randomized held-out experiments and report dataset, versions, provider usage, errors and confidence intervals before making claims.

The live integration workflow starts HydraDB 0.5.0 in Docker, seeds fixture data, launches the gateway and runs live evaluation. No successful run is asserted by this README.

## Deployment and security

![Single-replica deployment with persistent policy state](docs/images/deployment.svg)

```bash
docker build -t hydracontext:local .
# Use an HTTPS upstream reachable from the container, and supply secrets securely.
docker run --rm --env-file .env -p 127.0.0.1:8080:8080 -v hydracontext-state:/state -e STATE_DB=/state/context.db hydracontext:local
```

The Kubernetes example requires an externally created Secret, accessible image, HTTPS ingress and network policy. Single replica and single worker preserve the SQLite deployment model. A local SQLite file is not a distributed learning store. See [operations guide](docs/OPERATIONS.md).

![Authentication, provenance and untrusted data boundaries](docs/images/security.svg)

All authorized callers share one configured graph scope. There are no per-document ACLs. Separate tenants at the upstream credential and deployment level. Optional provider calls are data egress. Never use graph text as privileged instructions, and do not grant the generation model autonomous tools. See [security policy](SECURITY.md).

![Bounded admission and failure handling](docs/images/failure.svg)

### Configuration

| Variable | Purpose / default |
| --- | --- |
| HYDRA_URL / HYDRA_TOKEN | Upstream origin and secret |
| HYDRA_GRAPH / NAMESPACE / CELL | Scope; default / default / cell-0 |
| CONTEXT_API_TOKEN | Required minimum 32 characters |
| STATE_DB | Local SQLite state |
| LLM_URL / LLM_TOKEN / LLM_MODEL | Optional configured provider |
| EMBEDDING_MODEL | Optional semantic model |
| TOKENIZER_MODEL | Supported tokenizer model |
| AUTO_TUNE | false |
| CACHE_TTL_SECONDS | 10, maximum 60 |
| MAX_CONCURRENCY | 16, maximum 64 |
| MAX_CONTEXT_TOKENS | 8192, maximum 32768 |

## Repository layout

```text
hydracontext/
  api.py            HTTP gateway, auth, admission, metrics
  hydra.py          Typed HydraDB adapter
  retrieval.py      BM25, semantic fusion, conflict detection
  compiler.py       Token-budgeted context packing
  policy.py         Durable feedback and depth bandit
  cache.py          TTL cache and transition predictor
  engine.py         Context orchestration
  llm.py            Optional provider adapter
  mcp_server.py     MCP stdio tool
bench/              Dedicated graph fixture and live evaluation
tests/              Unit, mock API and SVG tests
docs/               Design, operations and graphics
deploy/             Kubernetes example
.github/workflows/  Build and live integration CI
```

## Animated diagrams

All diagrams have explicit dimensions and no JavaScript or external assets. Static images remain the primary documentation. These local animations also display readable static content when the viewer disables motion.

![Animated architecture](docs/animations/architecture.svg)

![Animated retrieval](docs/animations/retrieval.svg)

![Animated feedback loop](docs/animations/learning.svg)

![Animated prefetch](docs/animations/prefetch.svg)

## Roadmap

![Verification and future engineering milestones](docs/images/roadmap.svg)

- Verify build and live HydraDB dialect compatibility on pinned releases.
- Add larger graph workload, concurrency, fault-injection and provider cost tests.
- Evaluate adaptive depth and semantic reranking against held-out task datasets.
- Introduce explicit causal schema and validated causal reasoning.
- Add fine-grained ACLs, distributed policy storage and cache invalidation before multi-tenant scaling.

## References

- [HydraDB](https://github.com/hydra-db/hydradb)
- [HydraDB usage](https://github.com/hydra-db/hydradb/blob/main/USING-HYDRADB.md)
- [HydraDB architecture](https://github.com/hydra-db/hydradb/blob/main/architecture.md)
- [HydraDB benchmarks](https://github.com/hydra-db/benchmark)

Independent project; upstream license and contribution rules apply to upstream code.
