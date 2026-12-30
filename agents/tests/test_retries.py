import unittest

from homelab_agents.retries import RETRIES, complete_reply


class Broken(Exception):
    """A reply that broke off."""


class CompleteReplyTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.calls = 0
        self.waits = 0

    async def reply(self, *replies):
        """Run complete_reply against scripted replies. An exception in a reply is raised at that point."""

        async def attempt():
            pieces = replies[min(self.calls, len(replies) - 1)]
            self.calls += 1
            for piece in pieces:
                if isinstance(piece, Exception):
                    raise piece
                yield piece

        async def wait():
            self.waits += 1

        return await complete_reply(attempt, lambda error, started: isinstance(error, Broken) and started, wait)

    async def test_returns_a_complete_reply_without_asking_again(self):
        self.assertEqual(["a", "b"], await self.reply(["a", "b"]))
        self.assertEqual((1, 0), (self.calls, self.waits))

    async def test_drops_the_broken_part_and_asks_again(self):
        self.assertEqual(["c", "d"], await self.reply(["a", Broken()], ["c", "d"]))
        self.assertEqual((2, 1), (self.calls, self.waits))

    async def test_gives_up_with_the_last_error(self):
        with self.assertRaises(Broken):
            await self.reply(["a", Broken()])
        self.assertEqual(1 + RETRIES, self.calls)

    async def test_other_errors_stop_at_once(self):
        for pieces in (["a", ValueError("too big")], [Broken("before the reply started")]):
            with self.subTest(pieces=pieces):
                self.calls = 0
                with self.assertRaises((ValueError, Broken)):
                    await self.reply(pieces)
                self.assertEqual(1, self.calls)


if __name__ == "__main__":
    unittest.main()
