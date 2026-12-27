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


if __name__ == "__main__":
    unittest.main()
