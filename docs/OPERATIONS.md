# Operations

Run one worker per SQLite state volume. Use a secret manager for API, HydraDB and optional LLM provider tokens. Bind loopback for development; production requires TLS ingress, network policy, rate limiting and a dedicated upstream graph scope. Monitor health and upstream admin readiness independently. Set a budget for provider calls and protect data egress. The readiness endpoint tests public health connectivity, not full storage readiness.

Back up SQLite state (using SQLite backup API or consistent volume snapshot). Restore offline before starting the service. Disabling AUTO_TUNE restores fixed default hop depth 2; explicit request hops always win. Cache TTL zero disables candidate cache. Restart clears process cache and prediction history. Inspect /v1/policy for feedback counts; evaluate before tuning. Do not interpret UCB scores as accuracy or cost savings.

CI runs unit tests and container build. Live smoke workflow runs a pinned upstream Docker release; results depend on registry availability and compatible dialect. No CI success or production certification is claimed until actual runs succeed.
