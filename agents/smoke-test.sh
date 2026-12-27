#!/usr/bin/env bash
# Starts the image like the cluster does and checks login and agent registration.
# Needs no FreeLLMAPI or Prometheus: it never sends a message to the agent.
set -euo pipefail
image=$1
token=smoke-test
url=http://127.0.0.1:8080

container=$(docker run -d --read-only --tmpfs /tmp -p 127.0.0.1:8080:8080 \
  -e DEVUI_AUTH_TOKEN="$token" -e PROMETHEUS_URL=http://prometheus.invalid \
  -e OPENAI_BASE_URL=http://freellmapi.invalid/v1 -e OPENAI_API_KEY=unused \
  -e OPENAI_CHAT_COMPLETION_MODEL=auto "$image")
trap 'docker logs "$container"; docker rm -f "$container" >/dev/null' EXIT

curl -fsS --retry 30 --retry-delay 1 --retry-all-errors "$url/health"
status=$(curl -s -o /dev/null -w '%{http_code}' "$url/v1/entities")
[ "$status" = 401 ] || { echo "expected 401 without a token, got $status"; exit 1; }
curl -fsS -H "Authorization: Bearer $token" "$url/v1/entities" | grep homelab-watcher
