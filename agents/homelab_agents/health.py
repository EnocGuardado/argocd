"""Fixed health checks, so the facts come from Prometheus and not from the model."""

from collections.abc import Callable
from dataclasses import dataclass

from .prometheus import Sample

Query = Callable[[str], list[Sample]]


@dataclass(frozen=True)
class Check:
    title: str
    promql: str  # returns one sample per problem
    source: str  # metric that must exist, otherwise "no problems" means nothing
    describe: Callable[[dict[str, str], float], str]


# node-exporter labels samples by IP address; this adds the node name.
WITH_NODENAME = "* on (instance) group_left (nodename) node_uname_info"

CHECKS = [
    Check(
        "Nodes not ready",
        'kube_node_status_condition{condition="Ready",status="true"} == 0',
        "kube_node_status_condition",
        lambda labels, _: labels["node"],
    ),
    Check(
        "Pods pending or failed",
        'kube_pod_status_phase{phase=~"Pending|Failed|Unknown"} == 1',
        "kube_pod_status_phase",
        lambda labels, _: f"{labels['namespace']}/{labels['pod']} ({labels['phase']})",
    ),
    Check(
        "Pod restarts in 24h",
        "sum by (namespace, pod) (increase(kube_pod_container_status_restarts_total[24h])) >= 1",
        "kube_pod_container_status_restarts_total",
        lambda labels, value: f"{labels['namespace']}/{labels['pod']} ({value:.0f})",
    ),
    Check(
        "Node reboots in 24h",
        f"((time() - node_boot_time_seconds) < 86400) {WITH_NODENAME}",
        "node_boot_time_seconds",
        lambda labels, value: f"{labels['nodename']} ({value / 3600:.1f}h ago)",
    ),
    Check(
        "Disks under 15% free",
        'min by (nodename, mountpoint) ((100 * node_filesystem_avail_bytes{fstype!~"tmpfs|ramfs|overlay|squashfs"}'
        f" / node_filesystem_size_bytes) {WITH_NODENAME}) < 15",
        "node_filesystem_avail_bytes",
        lambda labels, value: f"{labels['nodename']} {labels['mountpoint']} ({value:.0f}% free)",
    ),
    Check(
        "Memory over 85% used",
        "(100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes))"
        f" {WITH_NODENAME} > 85",
        "node_memory_MemAvailable_bytes",
        lambda labels, value: f"{labels['nodename']} ({value:.0f}%)",
    ),
    Check(
        "Firing alerts",
        'count by (alertname, severity) (ALERTS{alertstate="firing",alertname!~"Watchdog|InfoInhibitor"})',
        # Watchdog always fires, so its absence means alerting itself is broken.
        'ALERTS{alertname="Watchdog",alertstate="firing"}',
        lambda labels, _: f"{labels['alertname']} ({labels.get('severity', 'none')})",
    ),
]


def _run(check: Check, query: Query) -> str:
    try:
        problems = [check.describe(labels, value) for labels, value in query(check.promql)]
        if problems:
            return f"PROBLEM {check.title}: {', '.join(problems)}"
        if not query(f"count({check.source})"):
            return f"UNKNOWN {check.title}: Prometheus has no {check.source} data"
        return f"OK {check.title}: none"
    except (OSError, ValueError) as error:
        return f"UNKNOWN {check.title}: {error}"


def health_report(query: Query) -> str:
    return "\n".join(_run(check, query) for check in CHECKS)
