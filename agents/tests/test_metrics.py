import unittest

from homelab_agents.metrics import metrics_table


class MetricsTableTest(unittest.TestCase):
    def test_limits_rows_and_says_how_many_were_left_out(self):
        samples = [({"pod": f"p{i}"}, float(i)) for i in range(45)]

        lines = metrics_table(lambda promql: samples, "up").splitlines()

        self.assertEqual("pod=p0 => 0", lines[0])
        self.assertEqual(41, len(lines))
        self.assertIn("5 more", lines[-1])


if __name__ == "__main__":
    unittest.main()
