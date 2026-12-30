import unittest

from homelab_agents.repeats import RepeatedFailures

FAILED = "Failed: 404: Not Found"


class RepeatedFailuresTest(unittest.TestCase):
    def setUp(self):
        self.failures = RepeatedFailures()

    def test_tells_the_agent_to_stop_after_the_same_call_fails_three_times(self):
        first, second, third = (self.failures.check(("read", "a.py"), FAILED) for _ in range(3))

        self.assertEqual([FAILED, FAILED], [first, second])
        self.assertTrue(third.startswith(FAILED))
        self.assertIn("STOP", third)

    def test_keeps_saying_so_while_the_agent_repeats_the_call(self):
        replies = [self.failures.check(("read", "a.py"), FAILED) for _ in range(5)]

        self.assertIn("failed 5 times", replies[-1])

    def test_starts_again_after_another_call_or_a_success(self):
        for call, reply in [(("read", "b.py"), FAILED), (("read", "a.py"), "text")]:
            with self.subTest(call=call, reply=reply):
                self.failures.check(("read", "a.py"), FAILED)
                self.failures.check(("read", "a.py"), FAILED)
                self.failures.check(call, reply)

                self.assertEqual(FAILED, self.failures.check(("read", "a.py"), FAILED))

    def test_never_stops_a_call_that_works(self):
        replies = {self.failures.check(("check_tests", "agent/web"), "RUNNING") for _ in range(9)}

        self.assertEqual({"RUNNING"}, replies)


if __name__ == "__main__":
    unittest.main()
