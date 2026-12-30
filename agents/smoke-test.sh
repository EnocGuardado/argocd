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

docker run --rm -i --read-only "$image" python - <<'PYTHON'
import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

from agent_framework.openai import OpenAIChatCompletionClient

from homelab_agents import broken_replies
from homelab_agents.coder import build_coder
from homelab_agents.retries import RETRIES

broken_replies.WAIT = 0
script, sessions = [], []


def chunk(delta, finish=None):
    return {"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "fake",
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}


def text(content, finish=None):
    return chunk({"role": "assistant", "content": content}, finish)


STALL = {"error": {"message": "stream stalled", "type": "stream_error"}}
CALL = chunk({"role": "assistant", "tool_calls": [{"index": 0, "id": "call_1", "type": "function", "function": {
    "name": "start_branch", "arguments": json.dumps({"branch": "agent/x"})}}]}, "tool_calls")


class FreeLLMAPI(BaseHTTPRequestHandler):
    """Answers each request with the next reply in the script: a status code or a list of events."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        sessions.append(self.headers.get("x-session-id"))
        reply = script.pop(0)
        self.close_connection = True
        if isinstance(reply, int):
            body = b'{"error": {"message": "refused", "type": "invalid_request_error"}}'
            self.send_response(reply)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        for event in reply:
            if event == "DROP":
                return  # close without the end marker, like a lost connection
            self.send(f"data: {json.dumps(event)}\n\n")
        self.send("data: [DONE]\n\n")
        self.wfile.write(b"0\r\n\r\n")

    def send(self, data):
        self.wfile.write(f"{len(data.encode()):x}\r\n{data}\r\n".encode())
        self.wfile.flush()


server = HTTPServer(("127.0.0.1", 0), FreeLLMAPI)
threading.Thread(target=server.serve_forever, daemon=True).start()


async def run(*replies):
    """Send one message to a new math-coder. Return its text, the branches it started and the session IDs."""
    script[:], sessions[:] = replies, []
    branches = []
    client = OpenAIChatCompletionClient(
        model="fake", api_key="unused", base_url=f"http://127.0.0.1:{server.server_port}/v1")
    agent = build_coder(SimpleNamespace(start_branch=branches.append), client)
    shown = ""
    try:
        async for update in agent.run("Start a branch", stream=True):
            shown += update.text or ""
    except Exception as error:
        shown += f"ERROR {error}"
    return shown, branches, list(sessions)


async def main():
    shown, branches, used = await run(
        [text("half"), STALL], [CALL], [text("half"), "DROP"], [text("All done", "stop")])
    assert shown == "All done", f"a broken reply is shown: {shown!r}"
    assert branches == ["agent/x"], f"the tool ran {len(branches)} times"
    first, second, third, fourth = used
    assert first is None and second and second == third and fourth and fourth != third, f"session IDs: {used}"

    shown, _, used = await run(*[[text("half"), STALL]] * (RETRIES + 2))
    assert len(used) == 1 + RETRIES and "stream stalled" in shown, f"{len(used)} calls: {shown!r}"

    shown, _, used = await run(413, [text("unexpected", "stop")])
    assert len(used) == 1 and "refused" in shown, f"{len(used)} calls: {shown!r}"
    print("math-coder repeats broken replies only")


asyncio.run(main())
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
