"""Let an MCP client run math-coder and the reviewer, and nothing else in DevUI."""

import asyncio
import logging
import os
from typing import Annotated, Any

import uvicorn
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from .coder_task import REVIEWER, CoderTask, DevUI
from .password import RequirePassword
from .review_steps import review_prompt

MAX_WAIT = 50  # seconds; stays below common client and proxy timeouts


def build_app(task: CoderTask, password: str, host: str) -> Any:
    """Build the web application. `host` is the name that clients use in the URL."""
    server = MCPServer("math-coder")

    @server.tool()
    async def start_task(prompt: Annotated[str, Field(description="The full instructions for math-coder.")]) -> str:
        """Start a math-coder task in a new chat. Only one task runs at a time. Start one only when the user asks."""
        return await asyncio.to_thread(task.start, prompt)

    @server.tool()
    async def start_review(
        pull_request: Annotated[int, Field(ge=1, description="Number of the pull request.")],
        request: Annotated[str, Field(description="The complete request that the pull request should fulfil.")],
        commit: Annotated[str, Field(pattern="^([0-9a-f]{40})?$", description="Review an earlier version.")] = "",
    ) -> str:
        """Let the read-only reviewer compare a pull request with its request. Uses the same single task slot."""
        return await asyncio.to_thread(task.start, review_prompt(pull_request, request, commit), REVIEWER)

    @server.tool()
    async def check_task(
        wait_seconds: Annotated[int, Field(ge=0, le=MAX_WAIT, description="Wait this long for the task to end.")] = 0,
    ) -> str:
        """Show the state, the last tool calls and the reply of the newest task or review."""
        return await asyncio.to_thread(task.check, wait_seconds)

    @server.tool()
    async def stop_task() -> str:
        """Stop the running task or review. Commits that were already made stay on their branch."""
        return await asyncio.to_thread(task.stop)

    @server.custom_route("/health", methods=["GET"])
    async def health(request: Request) -> Response:
        return JSONResponse({"status": "ok"})

    app = server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(allowed_hosts=[host]),
    )
    return RequirePassword(app, password)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    task = CoderTask(DevUI(os.environ["DEVUI_URL"], os.environ["DEVUI_AUTH_TOKEN"]))
    app = build_app(task, os.environ["CONNECTOR_PASSWORD"], os.environ["CONNECTOR_HOST"])
    # Health checks would fill the access log. Tasks are logged by CoderTask.
    uvicorn.run(app, host="0.0.0.0", port=8080, access_log=False)


if __name__ == "__main__":
    main()
