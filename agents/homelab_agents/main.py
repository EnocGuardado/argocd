"""Serve the homelab agents through DevUI."""

import asyncio
import logging
import os
from pathlib import Path
from typing import Annotated

from agent_framework import Agent, tool
from agent_framework.devui import serve
from agent_framework.openai import OpenAIChatCompletionClient

from .broken_replies import logged_client
from .coder import build_coder
from .github import Api, Repository, http_api
from .health import health_report
from .metrics import metrics_table
from .prometheus import Prometheus
from .reviewer import build_reviewer
from .reviews import Reviews
from .tracing import configure_tracing

INSTRUCTIONS = """\
You watch a nine-node RKE2 Kubernetes homelab. You can only read metrics; you cannot change anything.

- For any question about health or problems, call check_health first.
- Use query_metrics to dig deeper. State only what the tools returned, and never guess a number.
- UNKNOWN means the check could not run. Never describe it as healthy.
- Lead with what needs attention, most serious first, then suggest a next step for each.
- hp-worker-02 and hp-worker-03 have failing disks and reboot often. Mention it briefly; it is accepted.
- The Proxmox host behind the rke2-* nodes has short storage stalls that slow etcd. That is accepted too.
- Argo CD deploys this cluster from Git, so suggest manifest changes, not kubectl edits.
"""


def build_watcher(prometheus: Prometheus, client: OpenAIChatCompletionClient) -> Agent:
    # Both tools only read metrics, so they run without asking for approval.
    @tool(approval_mode="never_require")
    async def check_health() -> str:
        """Check nodes, pods, restarts, reboots, disks, memory and firing alerts."""
        return await asyncio.to_thread(health_report, prometheus.query)

    @tool(approval_mode="never_require")
    async def query_metrics(promql: Annotated[str, "A PromQL expression that returns an instant vector."]) -> str:
        """Run one read-only PromQL query against Prometheus."""
        return await asyncio.to_thread(metrics_table, prometheus.query, promql)

    return Agent(
        name="homelab-watcher",
        description="Checks the health of the homelab cluster and explains problems",
        instructions=INSTRUCTIONS,
        client=client,
        tools=[check_health, query_metrics],
    )


def github_api(token_file: str) -> Api:
    return http_api(lambda: Path(token_file).read_text().strip())


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    configure_tracing()
    # Kubernetes calls /health every few seconds, which would bury the lines about the agents.
    logging.getLogger("uvicorn.access").addFilter(lambda record: "/health" not in record.getMessage())
    # The clients read OPENAI_BASE_URL and OPENAI_API_KEY; the first also reads OPENAI_CHAT_COMPLETION_MODEL.
    agents = [build_watcher(Prometheus(os.environ["PROMETHEUS_URL"]), OpenAIChatCompletionClient())]
    if token_file := os.environ.get("GITHUB_TOKEN_FILE"):
        repository = Repository(os.environ["CODER_REPOSITORY"], github_api(token_file))
        agents.append(build_coder(repository, logged_client(os.environ["CODER_MODEL"])))
    if token_file := os.environ.get("REVIEWER_TOKEN_FILE"):
        reviews = Reviews(os.environ["CODER_REPOSITORY"], github_api(token_file))
        agents.append(build_reviewer(reviews, logged_client(os.environ["REVIEWER_MODEL"])))
    # Binding beyond localhost makes DevUI require DEVUI_AUTH_TOKEN.
    serve(entities=agents, host="0.0.0.0", port=8080, mode="user")


if __name__ == "__main__":
    main()
