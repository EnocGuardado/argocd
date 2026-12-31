import unittest

from homelab_agents.repeats import ATTEMPTS, FailedAttempts, RepeatedFailures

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


class FailedAttemptsTest(unittest.TestCase):
    LOG = "FAILED\n--- test\nAssertionError"

    def setUp(self):
        self.attempts = FailedAttempts()

    def check_failing(self, code):
        return self.attempts.check("agent/web", code, self.LOG)

    def test_tells_the_agent_to_stop_after_too_many_failed_versions(self):
        replies = [self.check_failing(f"version {n}") for n in range(ATTEMPTS)]

        self.assertEqual([self.LOG] * (ATTEMPTS - 1), replies[:-1])
        self.assertIn("STOP", replies[-1])

    def test_allows_new_attempts_after_it_stopped(self):
        for n in range(ATTEMPTS):
            self.check_failing(f"version {n}")

        self.assertEqual(self.LOG, self.check_failing("version after the user helped"))

    def test_counts_a_version_once_however_often_it_is_checked(self):
        replies = [self.check_failing("same") for _ in range(ATTEMPTS * 2)]

        self.assertFalse(any("STOP" in reply for reply in replies))

    def test_says_when_nothing_changed_since_the_last_check(self):
        first, second = self.check_failing("same"), self.check_failing("same")

        self.assertEqual(self.LOG, first)
        self.assertIn("has not changed", second)

    def test_says_when_the_agent_goes_back_to_a_version_that_failed(self):
        self.check_failing("first")
        self.check_failing("second")

        reply = self.check_failing("first")

        self.assertIn(self.LOG, reply)
        self.assertIn("same code as attempt 1", reply)

    def test_starts_again_when_the_tests_pass(self):
        for n in range(ATTEMPTS - 1):
            self.check_failing(f"version {n}")
        self.assertEqual("PASSED", self.attempts.check("agent/web", "good", "PASSED"))

        self.assertEqual(self.LOG, self.check_failing("a later change"))

    def test_keeps_branches_apart(self):
        for n in range(ATTEMPTS - 1):
            self.check_failing(f"version {n}")

        self.assertEqual(self.LOG, self.attempts.check("agent/other", "x", self.LOG))


if __name__ == "__main__":
    unittest.main()
