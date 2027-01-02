"""Run one task of math-coder or the reviewer at a time through DevUI."""

import json
import logging
import socket
import threading
import time
from collections.abc import Iterator
from http.client import HTTPConnection, HTTPException
from typing import Any
from urllib.parse import urlsplit

CODER = "math-coder"
REVIEWER = "reviewer"
CONNECT_TIMEOUT = 30
# Nothing arrives while a model thinks, and FreeLLMAPI may try several slow models for one reply.
SILENCE_TIMEOUT = 1800
STEPS_SHOWN = 15

logger = logging.getLogger(__name__)


def review_prompt(pull_request: int, request: str, commit: str = "") -> str:
    """The task for the reviewer. Empty without a request, since nothing could then be compared with it."""
    if not request.strip():
        return ""
    version = f"commit {commit}" if commit else "its newest commit"
    return f"Review pull request {pull_request} at {version}. This was the complete request:\n\n{request.strip()}"


class DevUIError(Exception):
    """DevUI refused a request or cannot be reached."""


def _short(value: object, limit: int) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else f"{text[:limit]}..."


class Run:
    """The event stream of one task. DevUI also cancels the task when this connection closes."""

    def __init__(self, connection: HTTPConnection, sock: socket.socket, response: Any) -> None:
        self._connection = connection
        self._socket = sock
        self._response = response
        self.id = response.headers.get("X-Response-ID", "")

    def events(self) -> Iterator[dict[str, Any]]:
        try:
            for line in self._response:
                data = line.removeprefix(b"data: ").strip()
                if line.startswith(b"data: ") and data != b"[DONE]":
                    yield json.loads(data)
        finally:
            self._connection.close()

    def disconnect(self) -> None:
        try:
            self._socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass  # already closed


class DevUI:
    def __init__(self, url: str, token: str) -> None:
        self._address = urlsplit(url).netloc
        self._headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def start(self, prompt: str, name: str) -> Run:
        """Send the prompt to an agent in a new chat, which also shows up in the DevUI web page."""
        entities = self._json("GET", "/v1/entities")["entities"]
        # The ID changes whenever the agents restart.
        agent = next((entity["id"] for entity in entities if entity["name"] == name), None)
        if agent is None:
            raise DevUIError(f"{name} is not running in DevUI")
        chat = self._json("POST", "/v1/conversations", {"metadata": {"agent_id": agent}})["id"]
        body = {"metadata": {"entity_id": agent}, "conversation": chat, "input": prompt, "stream": True}
        connection, response = self._send("POST", "/v1/responses", body)
        sock = connection.sock
        sock.settimeout(SILENCE_TIMEOUT)
        return Run(connection, sock, response)

    def cancel(self, run: Run) -> None:
        self._json("POST", f"/v1/responses/{run.id}/cancel")

    def _json(self, method: str, path: str, body: object = None) -> Any:
        connection, response = self._send(method, path, body)
        try:
            return json.load(response)
        except (OSError, HTTPException, ValueError) as error:
            raise DevUIError(f"DevUI sent an unreadable answer: {error}") from error
        finally:
            connection.close()

    def _send(self, method: str, path: str, body: object = None) -> tuple[HTTPConnection, Any]:
        connection = HTTPConnection(self._address, timeout=CONNECT_TIMEOUT)
        try:
            connection.request(method, path, None if body is None else json.dumps(body), self._headers)
            response = connection.getresponse()
            if response.status == 200:
                return connection, response
            reason = f"DevUI answered {response.status}: {_short(response.read().decode(errors='replace'), 300)}"
        except (OSError, HTTPException) as error:
            reason = f"DevUI cannot be reached: {error}"
        connection.close()
        raise DevUIError(reason)


class Progress:
    """What a task did so far, from DevUI's events."""

    def __init__(self) -> None:
        self.completed = False
        self.error = ""
        self.reply = ""
        self._calls: dict[str, dict[str, str]] = {}

    def add(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "response.output_text.delta":
            self.reply += event["delta"]
        elif kind == "response.output_item.added" and event["item"].get("type") == "function_call":
            self._calls[event["item"]["id"]] = {"name": event["item"]["name"], "arguments": "", "result": "running"}
            self.reply = ""
        elif kind == "response.function_call_arguments.delta" and event["item_id"] in self._calls:
            self._calls[event["item_id"]]["arguments"] += event["delta"]
        elif kind == "response.function_result.complete" and event["call_id"] in self._calls:
            self._calls[event["call_id"]]["result"] = event["output"]
        elif kind == "response.completed":
            self.completed = True
        elif kind == "response.failed":
            self.error = (event["response"].get("error") or {}).get("message") or "unknown error"
        elif event.get("object") == "error":
            self.error = event["error"]["message"]

    @property
    def steps(self) -> list[str]:
        return [
            f"{call['name']}({self._arguments(call['arguments'])}): {_short(call['result'], 200)}"
            for call in list(self._calls.values())
        ]

    @staticmethod
    def _arguments(sent: str) -> str:
        try:
            return ", ".join(f"{name}={_short(value, 60)}" for name, value in json.loads(sent or "{}").items())
        except (ValueError, AttributeError):
            return _short(sent, 120)


class CoderTask:
    CANCEL_WAIT = 10.0

    def __init__(self, devui: DevUI) -> None:
        self._devui = devui
        self._lock = threading.Lock()  # held while a task starts or stops
        self._run: Run | None = None
        self._reader: threading.Thread | None = None
        self._progress = Progress()
        self._state = ""
        self._stopping = False
        self._began = self._ended = 0.0

    def start(self, prompt: str, agent: str = CODER) -> str:
        if not prompt.strip():
            return "Not started: the prompt is empty."
        with self._lock:
            if self._reader and self._reader.is_alive():
                return "Not started: a task is still running. Check it or stop it first."
            try:
                run = self._devui.start(prompt, agent)
            except DevUIError as error:
                return f"Not started: {error}"
            logger.info("Started %s as %s with this prompt: %s", agent, run.id, prompt)
            self._run, self._progress = run, Progress()
            self._state, self._stopping = "RUNNING", False
            self._began = time.monotonic()
            self._reader = threading.Thread(target=self._read, args=(run, self._progress), daemon=True)
            self._reader.start()
        return f"Started {agent}. A task often takes 10 to 60 minutes."

    def check(self, wait: float = 0) -> str:
        """Describe the newest task, after waiting up to `wait` seconds for it to end."""
        reader = self._reader
        if reader is None:
            return "No task was started since the connector started."
        reader.join(wait)
        progress, state = self._progress, self._state
        minutes = ((self._ended if state != "RUNNING" else time.monotonic()) - self._began) / 60
        steps = progress.steps
        lines = [f"{state} after {minutes:.1f} minutes and {len(steps)} tool calls"]
        if state == "FAILED":
            lines.append(f"Error: {progress.error}")
        if steps:
            lines += ["", "Last tool calls:", *(f"- {step}" for step in steps[-STEPS_SHOWN:])]
        if progress.reply:
            lines += ["", "Reply:" if state == "FINISHED" else "Text so far:", progress.reply]
        return "\n".join(lines)

    def stop(self) -> str:
        with self._lock:
            if self._run is None or self._reader is None or not self._reader.is_alive():
                return "No task is running."
            self._stopping = True
            try:
                self._devui.cancel(self._run)
                self._reader.join(self.CANCEL_WAIT)
            except DevUIError as error:
                logger.warning("Cancel request failed, disconnecting instead: %s", error)
            if self._reader.is_alive():
                self._run.disconnect()
                self._reader.join(self.CANCEL_WAIT)
            if self._reader.is_alive():
                return "The task did not stop. Restart the homelab-agents pod to end it."
        return self.check()

    def _read(self, run: Run, progress: Progress) -> None:
        problem = "the connection to DevUI ended early"
        try:
            for event in run.events():
                progress.add(event)
        except Exception as error:  # whatever happens, the task must not look like it is still running
            problem = f"{problem}: {error!r}"
        self._ended = time.monotonic()
        if progress.completed:
            self._state = "FINISHED"
        elif self._stopping:
            self._state = "STOPPED"
        else:
            progress.error = progress.error or problem
            self._state = "FAILED"
        logger.info("%s: %s %s", run.id, self._state, progress.error)
