import unittest

from homelab_agents.metrics import metrics_table


class MetricsTableTest(unittest.TestCase):
    def test_limits_rows_and_says_how_many_were_left_out(self):
        samples = [({"pod": f"p{i}"}, float(i)) for i in range(45)]

        lines = metrics_table(lambda promql: samples, "up").splitlines()

        self.assertEqual("pod=p0 => 0", lines[0])
        self.assertEqual(41, len(lines))
        self.assertIn("5 more", lines[-1])

    def test_explains_empty_and_failed_queries(self):
        def broken(promql):
            raise ValueError("HTTP Error 400: Bad Request")

        self.assertIn("No data", metrics_table(lambda promql: [], "nope"))
        self.assertIn("Query failed: HTTP Error 400", metrics_table(broken, "up{"))


if __name__ == "__main__":
    unittest.main()
