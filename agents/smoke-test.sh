#!/usr/bin/env bash
# Starts the image like the cluster does and checks login and agent registration.
# Needs no FreeLLMAPI, Prometheus or GitHub: it never sends a message to the agent.
set -euo pipefail
image=$1
token=smoke-test
url=http://127.0.0.1:8080

docker run --rm -i --read-only "$image" python - <<'PYTHON'
from agent_framework.openai import OpenAIChatCompletionClient
from homelab_agents.coder import MAX_ROUNDS, build_coder

client = OpenAIChatCompletionClient(model="unused", api_key="unused", base_url="http://unused.invalid/v1")
build_coder(None, client)
rounds = client.function_invocation_configuration["max_iterations"]
assert rounds == MAX_ROUNDS, f"math-coder may use {rounds} rounds, expected {MAX_ROUNDS}"
print("math-coder may use", rounds, "rounds per message")
PYTHON

docker run --rm -i --read-only -e OTEL_SERVICE_NAME=homelab-agents -e OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf \
  -e OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=http://127.0.0.1:4318/v1/traces "$image" python - <<'PYTHON'
import asyncio
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from agent_framework_devui import DevServer
from opentelemetry import trace

from homelab_agents.tracing import configure_tracing

received = []


class Collector(BaseHTTPRequestHandler):
    def do_POST(self):
        received.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.end_headers()


threading.Thread(target=HTTPServer(("127.0.0.1", 4318), Collector).serve_forever, daemon=True).start()
configure_tracing()
app = DevServer(host="127.0.0.1").get_app()


async def visit(path):
    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        pass

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
             "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "", "headers": [],
             "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8080)}
    await app(scope, receive, send)


asyncio.run(visit("/health"))
asyncio.run(visit("/v1/entities"))
with trace.get_tracer("smoke-test").start_as_current_span("smoke-test-span"):
    pass
trace.get_tracer_provider().force_flush()
assert received, "no trace was sent"
assert {path for path, _ in received} == {"/v1/traces"}, received
sent = b"".join(body for _, body in received)
for expected in (b"smoke-test-span", b"homelab-agents", b"/v1/entities"):
    assert expected in sent, f"{expected} is missing: {sent}"
assert b"/health" not in sent, f"health checks are traced: {sent}"
print("traces are sent, without health checks")
PYTHON

container=$(docker run -d --read-only --tmpfs /tmp -p 127.0.0.1:8080:8080 \
  -e DEVUI_AUTH_TOKEN="$token" -e PROMETHEUS_URL=http://prometheus.invalid \
  -e OPENAI_BASE_URL=http://freellmapi.invalid/v1 -e OPENAI_API_KEY=unused \
  -e OPENAI_CHAT_COMPLETION_MODEL=auto -e GITHUB_TOKEN=unused \
  -e CODER_REPOSITORY=example/example -e CODER_MODEL=auto "$image")
trap 'docker logs "$container"; docker rm -f "$container" >/dev/null' EXIT

curl -fsS --retry 30 --retry-delay 1 --retry-all-errors "$url/health"
status=$(curl -s -o /dev/null -w '%{http_code}' "$url/v1/entities")
[ "$status" = 401 ] || { echo "expected 401 without a token, got $status"; exit 1; }
entities=$(curl -fsS -H "Authorization: Bearer $token" "$url/v1/entities")
for agent in homelab-watcher math-coder; do
  grep -q "$agent" <<<"$entities" || { echo "$agent is not registered: $entities"; exit 1; }
done
echo "all agents registered"
