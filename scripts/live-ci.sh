#!/usr/bin/env bash
set -euo pipefail
export HYDRA_TOKEN=local-development-token-32-bytes CONTEXT_API_TOKEN=local-context-ci-token-32-bytes-minimum
export HYDRA_URL=http://127.0.0.1:8443 CONTEXT_URL=http://127.0.0.1:8080
export HYDRA_GRAPH=default HYDRA_NAMESPACE=default HYDRA_CELL=cell-0
dir="$(mktemp -d)"
pid=""
cleanup() {
  if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; fi
  docker logs hydracontext-ci-db 2>&1 | tail -100 || true
  docker rm -f hydracontext-ci-db >/dev/null 2>&1 || true
  sudo rm -rf "$dir"
}
trap cleanup EXIT
chmod 755 "$dir";mkdir "$dir/store"
printf '%s\n' "$HYDRA_TOKEN" > "$dir/token";chmod 600 "$dir/token"
sudo chown -R 10001:10001 "$dir/store" "$dir/token"
export STATE_DB="$dir/state.db"
docker run -d --name hydracontext-ci-db -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 \
  -v "$dir/store:/data" -v "$dir/token:/run/secrets/auth-token:ro" \
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true ghcr.io/hydra-db/hydradb:0.5.0
for i in $(seq 1 90); do curl -fsS http://127.0.0.1:9090/readyz && break || sleep 2; done
curl -fsS http://127.0.0.1:9090/readyz
python bench/seed.py --confirm-dedicated-graph
uvicorn hydracontext.api:app --host 127.0.0.1 --port 8080 &
pid=$!
for i in $(seq 1 30); do curl -fsS http://127.0.0.1:8080/readyz && break || sleep 1; done
curl -fsS http://127.0.0.1:8080/readyz
python bench/evaluate.py
python -c 'import json; x=json.load(open("results/eval.json")); assert any(r["recall"]>0 for r in x["rows"]); assert any(r["conflicts"]>0 for r in x["rows"])'
