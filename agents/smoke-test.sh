#!/usr/bin/env bash
# Starts the image like the cluster does and checks login and agent registration.
# Needs no FreeLLMAPI, Prometheus or GitHub: a fake model answers the agent.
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
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

from homelab_agents import broken_replies
from homelab_agents.coder import build_coder
from homelab_agents.retries import RETRIES

broken_replies.WAIT = 0
lines = []
log = logging.getLogger("homelab_agents.model_calls")
log.setLevel(logging.INFO)
log.addFilter(lambda record: lines.append(record.getMessage()))
script, sessions, requests = [], [], []


def chunk(delta, finish=None):
    return {"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "fake",
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}


def text(content, finish=None):
    return chunk({"role": "assistant", "content": content}, finish)


STALL = {"error": {"message": "stream stalled", "type": "stream_error"}}


def call(arguments):
    return chunk({"role": "assistant", "tool_calls": [{"index": 0, "id": "call_1", "type": "function", "function": {
        "name": "start_branch", "arguments": json.dumps(arguments)}}]}, "tool_calls")


class FreeLLMAPI(BaseHTTPRequestHandler):
    """Answers each request with the next reply in the script: a status code or a list of events."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_POST(self):
        requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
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
        self.send_header("X-Routed-Via", f"fake/{len(requests)}")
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
    client = broken_replies.logged_client(
        "fake", api_key="unused", base_url=f"http://127.0.0.1:{server.server_port}/v1")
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
        [text("half"), STALL], [call({"branch": "agent/x"})], [text("half"), "DROP"], [text("All done", "stop")])
    assert shown == "All done", f"a broken reply is shown: {shown!r}"
    assert branches == ["agent/x"], f"the tool ran {len(branches)} times"
    first, second, third, fourth = used
    assert first is None and second and second == third and fourth and fourth != third, f"session IDs: {used}"

    shown, _, used = await run(*[[text("half"), STALL]] * (RETRIES + 2))
    assert len(used) == 1 + RETRIES and "stream stalled" in shown, f"{len(used)} calls: {shown!r}"

    shown, _, used = await run(413, [text("unexpected", "stop")])
    assert len(used) == 1 and "refused" in shown, f"{len(used)} calls: {shown!r}"
    print("math-coder repeats broken replies only")

    await run([call({})], [text("All done", "stop")])
    reply = str(requests[-1]["messages"][-1]["content"])
    assert "Field required" in reply, f"the reply does not name the missing argument: {reply!r}"
    print("math-coder learns which argument is missing")

    requests.clear()
    lines.clear()
    usage = {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15}
    await run([text("half"), STALL], [text("All done", "stop"), {**text(""), "choices": [], "usage": usage}])
    broken, complete = lines
    assert "result=ChatClientException model=fake/1 " in broken, broken
    assert "result=ok model=fake/2 " in complete and "tokens_in=12 tokens_out=3" in complete, complete
    print("each model call is logged with its model and tokens")


asyncio.run(main())
PYTHON

docker run --rm -i --read-only --tmpfs /tmp "$image" python - <<'PYTHON'
import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import httpx2
import uvicorn
from agent_framework.openai import OpenAIChatCompletionClient
from agent_framework_devui import DevServer
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from homelab_agents.coder import build_coder
from homelab_agents.coder_task import CoderTask, DevUI
from homelab_agents.connector import build_app
from homelab_agents.reviewer import build_reviewer
from homelab_agents.reviews import Change

DEVUI, CONNECTOR = 8081, 8082
PASSWORD = "smoke-test-password-" * 2
URL = f"http://127.0.0.1:{CONNECTOR}/mcp"
branches, asked, release = [], threading.Event(), threading.Event()
FINDING = [{"number": 1, "done": True, "path": "page.md", "quote": "2 + 2 = 5",
            "line": 1, "ok": False, "problem": "It is 4."}]


class Model(BaseHTTPRequestHandler):
    """Starts a branch, then says goodbye. Told "Please hang", it starts the branch only after `release`."""

    def log_message(self, *args):
        pass

    def do_POST(self):
        messages = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"]
        review = "Answer only with JSON" in str(messages)
        if review and "disprove" in str(messages):  # the review has to go on without this answer
            self.send_error(400)
            return
        branch = "agent/one"
        if "Please hang" in str(messages):
            branch = "agent/two"
            asked.set()
            release.wait(60)
        call = {"index": 0, "id": "call_1", "type": "function",
                "function": {"name": "start_branch", "arguments": json.dumps({"branch": branch})}}
        done = review or messages[-1]["role"] == "tool"
        delta = {"content": json.dumps(FINDING) if review else "All done"} if done else {"tool_calls": [call]}
        chunk = {"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "fake", "choices": [
            {"index": 0, "delta": {"role": "assistant", **delta}, "finish_reason": "stop" if done else "tool_calls"}]}
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n".encode())
        except OSError:
            pass  # the task was stopped


def serve(app, port):
    threading.Thread(target=uvicorn.run, args=(app,), daemon=True,
                     kwargs={"host": "127.0.0.1", "port": port, "log_level": "warning"}).start()
    for _ in range(100):
        try:
            return urlopen(f"http://127.0.0.1:{port}/health", timeout=5).close()
        except OSError:
            time.sleep(0.1)
    raise SystemExit(f"nothing answers on port {port}")


model = ThreadingHTTPServer(("127.0.0.1", 0), Model)
threading.Thread(target=model.serve_forever, daemon=True).start()
client = OpenAIChatCompletionClient(
    model="fake", api_key="unused", base_url=f"http://127.0.0.1:{model.server_port}/v1")
devui = DevServer(host="127.0.0.1", port=DEVUI, mode="user", auth_token="devui-token")
devui.register_entities([
    build_coder(SimpleNamespace(start_branch=branches.append), client),
    build_reviewer(SimpleNamespace(
        newest=lambda number: "a" * 40,
        changes=lambda commit: [Change("page.md", frozenset({"2 + 2 = 5"}))],
        list_files=lambda commit: ["page.md"],
        read_file=lambda commit, path: "2 + 2 = 5",
    ), client),
])
serve(devui.get_app(), DEVUI)
task = CoderTask(DevUI(f"http://127.0.0.1:{DEVUI}", "devui-token"))
serve(build_app(task, PASSWORD, f"127.0.0.1:{CONNECTOR}"), CONNECTOR)

for headers in ({}, {"Authorization": "Bearer devui-token"}):
    try:
        urlopen(Request(URL, data=b"{}", headers=headers), timeout=5)
        raise SystemExit("the connector answers without its password")
    except HTTPError as error:
        assert error.code == 401, f"expected 401, got {error.code}"


async def main():
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {PASSWORD}"}, timeout=60) as http:
        async with Client(streamable_http_client(URL, http_client=http)) as mcp:

            async def use(tool, **arguments):
                result = await mcp.call_tool(tool, arguments)
                assert not result.is_error, result
                return result.content[0].text

            tools = {tool.name for tool in (await mcp.list_tools()).tools}
            assert tools == {"start_task", "start_review", "check_task", "stop_task"}, tools

            reply = await use("start_task", prompt="Start a branch")
            assert reply.startswith("Started"), reply
            report = await use("check_task", wait_seconds=30)
            assert report.startswith("FINISHED") and "All done" in report, report
            assert "start_branch(branch=agent/one): Done" in report, report
            assert branches == ["agent/one"], branches

            reply = await use("start_review", pull_request=7, request="Add a page")
            assert reply.startswith("Started reviewer"), reply
            report = await use("check_task", wait_seconds=30)
            assert report.startswith("FINISHED") and "VERDICT: CHANGES NEEDED" in report, report
            assert '1. page.md:1 "2 + 2 = 5": It is 4.' in report, report

            reply = await use("start_task", prompt="Please hang")
            assert reply.startswith("Started"), reply
            assert await asyncio.to_thread(asked.wait, 30), "the model was not asked"
            reply = await use("start_task", prompt="Start a branch")
            assert reply.startswith("Not started"), reply
            report = await use("stop_task")
            assert report.startswith("STOPPED"), report

    # A task that goes on after the stop would now start its branch.
    release.set()
    await asyncio.sleep(3)
    assert branches == ["agent/one"], f"the stopped task went on: {branches}"
    print("the connector starts, checks and stops tasks and reviews")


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
  -e OPENAI_CHAT_COMPLETION_MODEL=auto -e GITHUB_TOKEN_FILE=/tmp/unused \
  -e CODER_REPOSITORY=example/example -e CODER_MODEL=auto \
  -e REVIEWER_TOKEN_FILE=/tmp/unused -e REVIEWER_MODEL=auto "$image")
trap 'docker logs "$container"; docker rm -f "$container" >/dev/null' EXIT

curl -fsS --retry 30 --retry-delay 1 --retry-all-errors "$url/health"
status=$(curl -s -o /dev/null -w '%{http_code}' "$url/v1/entities")
[ "$status" = 401 ] || { echo "expected 401 without a token, got $status"; exit 1; }
entities=$(curl -fsS -H "Authorization: Bearer $token" "$url/v1/entities")
for agent in homelab-watcher math-coder reviewer; do
  grep -q "$agent" <<<"$entities" || { echo "$agent is not registered: $entities"; exit 1; }
done
echo "all agents registered"
logs=$(docker logs "$container" 2>&1)
grep -q '/v1/entities' <<<"$logs" || { echo "requests are not logged"; exit 1; }
if grep -q '/health' <<<"$logs"; then echo "health checks fill the log"; exit 1; fi
echo "the log leaves out health checks"
