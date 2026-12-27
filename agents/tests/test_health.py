import unittest

from homelab_agents.health import health_report


def cluster(problems=None, missing=()):
    """Fake query function: healthy unless a metric is given problem samples or is missing."""

    def query(promql):
        if promql.startswith("count("):
            return [] if any(metric in promql for metric in missing) else [({}, 9.0)]
        return next((samples for metric, samples in (problems or {}).items() if metric in promql), [])

    return query


class HealthReportTest(unittest.TestCase):
    def test_names_nodes_that_are_not_ready(self):
        report = health_report(cluster({"kube_node_status_condition": [({"node": "hp-worker-02"}, 0.0)]}))

        self.assertIn("PROBLEM Nodes not ready: hp-worker-02", report)

    def test_missing_metrics_are_unknown_not_healthy(self):
        report = health_report(cluster(missing=["kube_node_status_condition"]))

        self.assertIn("UNKNOWN Nodes not ready", report)
        self.assertNotIn("OK Nodes not ready", report)

    def test_unreachable_prometheus_is_unknown_not_healthy(self):
        def unreachable(promql):
            raise OSError("connection refused")

        report = health_report(unreachable)

        self.assertIn("UNKNOWN Nodes not ready: connection refused", report)
        self.assertNotIn("OK ", report)

    def test_names_pods_that_are_not_running(self):
        labels = {"namespace": "freellmapi", "pod": "freellmapi-0", "phase": "Pending"}
        report = health_report(cluster({"kube_pod_status_phase": [(labels, 1.0)]}))

        self.assertIn("PROBLEM Pods pending or failed: freellmapi/freellmapi-0 (Pending)", report)

    def test_counts_container_restarts_in_the_last_day(self):
        labels = {"namespace": "monitoring", "pod": "kube-state-metrics"}
        report = health_report(cluster({"kube_pod_container_status_restarts_total": [(labels, 2.0007)]}))

        self.assertIn("PROBLEM Pod restarts in 24h: monitoring/kube-state-metrics (2)", report)

    def test_names_nodes_rebooted_in_the_last_day(self):
        report = health_report(cluster({"node_boot_time_seconds": [({"nodename": "hp-worker-03"}, 7200.0)]}))

        self.assertIn("PROBLEM Node reboots in 24h: hp-worker-03 (2.0h ago)", report)

    def test_names_disks_that_are_nearly_full(self):
        labels = {"nodename": "rke2-cp-01", "mountpoint": "/"}
        report = health_report(cluster({"node_filesystem_avail_bytes": [(labels, 8.4)]}))

        self.assertIn("PROBLEM Disks under 15% free: rke2-cp-01 / (8% free)", report)

    def test_names_nodes_short_of_memory(self):
        report = health_report(cluster({"node_memory_MemAvailable_bytes": [({"nodename": "rke2-cp-02"}, 87.6)]}))

        self.assertIn("PROBLEM Memory over 85% used: rke2-cp-02 (88%)", report)

    def test_names_firing_alerts(self):
        labels = {"alertname": "EtcdSlowBackendCommit", "severity": "warning"}
        report = health_report(cluster({"ALERTS": [(labels, 1.0)]}))

        self.assertIn("PROBLEM Firing alerts: EtcdSlowBackendCommit (warning)", report)


if __name__ == "__main__":
    unittest.main()
