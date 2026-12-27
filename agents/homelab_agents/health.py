"""Fixed health checks, so the facts come from Prometheus and not from the model."""

from collections.abc import Callable
from dataclasses import dataclass

from .prometheus import Sample

Query = Callable[[str], list[Sample]]


@dataclass(frozen=True)
class Check:
    title: str
    promql: str  # returns one sample per problem
    describe: Callable[[dict[str, str], float], str]


CHECKS = [
    Check(
        "Nodes not ready",
        'kube_node_status_condition{condition="Ready",status="true"} == 0',
        lambda labels, _: labels["node"],
    ),
]


def _run(check: Check, query: Query) -> str:
    problems = [check.describe(labels, value) for labels, value in query(check.promql)]
    return f"PROBLEM {check.title}: {', '.join(problems)}" if problems else f"OK {check.title}: none"


def health_report(query: Query) -> str:
    return "\n".join(_run(check, query) for check in CHECKS)
