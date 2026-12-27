import json
import unittest

from homelab_agents.prometheus import Prometheus


def vector(*samples):
    result = [{"metric": labels, "value": [1798397619.7, str(value)]} for labels, value in samples]
    return json.dumps({"status": "success", "data": {"resultType": "vector", "result": result}})


class PrometheusQueryTest(unittest.TestCase):
    def test_returns_labels_and_numeric_value_for_each_sample(self):
        prometheus = Prometheus("http://prometheus", fetch=lambda url: vector(({"node": "a"}, 1), ({"node": "b"}, 0.5)))

        self.assertEqual([({"node": "a"}, 1.0), ({"node": "b"}, 0.5)], prometheus.query("up"))


if __name__ == "__main__":
    unittest.main()
