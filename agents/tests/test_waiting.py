import unittest

from homelab_agents.github import NO_RESULTS, RUNNING
from homelab_agents.waiting import EVERY, FIRST, LIMIT, wait_for_result


class WaitForResultTest(unittest.IsolatedAsyncioTestCase):
    async def wait(self, *replies):
        """Return the reply that the agent gets, and after which pauses the results were read."""
        pauses = []

        async def check():
            return replies[min(len(pauses), len(replies)) - 1]

        async def sleep(seconds):
            pauses.append(seconds)

        with self.assertLogs("homelab_agents.waiting", "INFO") as logs:
            reply = await wait_for_result(check, sleep)
        self.log = logs.output[0]
        return reply, pauses

    async def test_waits_until_the_checks_end(self):
        reply, pauses = await self.wait(NO_RESULTS, RUNNING, RUNNING, "PASSED")

        self.assertEqual("PASSED", reply)
        self.assertEqual([FIRST, EVERY, EVERY, EVERY], pauses)

    async def test_returns_at_once_when_the_tests_hang_or_the_call_failed(self):
        for problem in ("RUNNING for more than 4 minutes, which is far too long.", "Failed: 404: Not Found"):
            with self.subTest(problem):
                self.assertEqual((problem, [FIRST]), await self.wait(problem))

    async def test_gives_up_after_the_limit(self):
        reply, pauses = await self.wait(RUNNING)

        self.assertEqual(RUNNING, reply)
        self.assertLessEqual(sum(pauses), LIMIT)
        self.assertGreater(sum(pauses), LIMIT - EVERY)

    async def test_logs_how_long_it_waited(self):
        await self.wait(RUNNING, "FAILED\n--- test\nlong log")

        self.assertIn(f"check_tests result=FAILED waited={FIRST + EVERY}s", self.log)
        self.assertNotIn("long log", self.log)


if __name__ == "__main__":
    unittest.main()
