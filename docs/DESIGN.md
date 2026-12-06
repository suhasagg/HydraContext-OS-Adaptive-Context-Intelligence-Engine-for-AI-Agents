# System design

## Scope and invariants
HydraDB remains the source of truth. The gateway compiles fixed parameterized graph queries against one configured graph, cell and namespace. One upstream query retrieves a bounded reachable neighborhood (1–3 hops, 128 candidates), preserving the server's bookmark and read epoch. No separate root resolution query is merged into a shared snapshot. Strong reads forward strong consistency; causal forwards optional singular bookmark; bounded-stale is explicit and uses a local cache. Temporal validity filters the currently retrieved evidence; it is not historical database time travel. Candidate cutoff by ID can omit relevant evidence; no exhaustive retrieval is claimed.

## Data plane
Authenticated request → admission guard → hop selection → fixed query → typed row decoding → temporal filter → lexical BM25 → optional embeddings and reciprocal rank fusion → token compiler → provenance envelope. Missing provenance or invalid dates exclude rows. Structured claim keys/values detect explicit contradictions, not free-text entailment. The compiler attempts to keep conflict alternatives together or omit them and reports omitted conflict groups. Stable prefix hash identifies identical system text; actual provider prefix caching depends on provider, model, framing and policy.

## Control plane
SQLite WAL stores opaque context ID, selected depth and feedback outcome. One feedback per context ID; unknown IDs reject. Opt-in UCB chooses among depths 1–3 using helpfulness and a bounded latency penalty. Explicit caller depth overrides the learner. This is a simple online bandit, not model training or recursive source modification. Feedback may be biased or poisoned; restrict evaluators and disable tuning if untrusted. Context IDs are pruned after seven days and capped at about 100,000; aggregate arm counters persist. Use single worker/replica with persistent state, or design a separate shared policy store before scaling.

## Cache and concurrency
Process-local LRU holds at most 128 candidate sets, TTL at most 60 seconds. Cache key is root and depth within immutable deployment scope. Cache never services strong or causal requests. Temporal filter and ranking rerun on each hit. External writes are not invalidated, hence bounded-stale is not a guarantee of commit age. Session-key transition predictor tracks bounded maps, learns recurring successors and schedules at most two concurrent speculative tasks; foreground admission and upstream concurrency are bounded. No persistent cache or global invalidation. Each request can return at most 128 candidates; individual text and source lengths are capped; upstream byte envelope max 2 MiB; input body 64 KiB. CPU-heavy embedding tokenization and SQLite should be profiled under realistic workloads.

## Graph model
Evidence nodes carry id, text, source, valid_from, valid_to, claim_key and claim_value; CONTEXT_LINK directed edges represent application-defined knowledge connections. A root can be an ordinary node. Edge meaning is not inferred as causal; causal relationships need an explicit domain schema and validation. The seed script uses documented labeled vertex batches followed by edge batches in a dedicated graph. No write endpoint is exposed.

## Faults and trust
429 when saturated; 502 for upstream error, invalid envelopes or partial cursor pages; 400 invalid budgets; 401 invalid bearer; 404 unknown context feedback. HTTP timeout and redirect policy bounded. LLM answers may still hallucinate; citation check only detects unknown numeric IDs, not factual entailment. The provider is configured server-side and no agent tools are granted. Network/TLS termination, per-principal policy, secret distribution and rate limiting remain deployment responsibilities.

## Evaluation
Compare strong reads at fixed depths against expected IDs, record recall, precision, token count and latency. Include temporal and contradiction cases, failure tests, and reproducible fixture versions. No live performance numbers are published. To measure KV savings, use provider-reported cached prompt tokens and same-model same-prefix comparisons with billing metadata. To measure adaptive gains, compare held-out task feedback against fixed depth with randomized assignment and confidence intervals.

## Next milestones
Verify against a pinned HydraDB release. Add larger graph workload tests, multi-tenant document ACLs, semantic entailment evaluation, causal relation modeling, distributed policy store, shared cache invalidation and production deployment load/chaos tests. These are not implemented.
