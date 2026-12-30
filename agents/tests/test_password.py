import unittest

from homelab_agents.password import MIN_LENGTH, RequirePassword

PASSWORD = "p" * MIN_LENGTH


class RequirePasswordTest(unittest.IsolatedAsyncioTestCase):
    async def status(self, path="/mcp", header=None, kind="http"):
        """Send one request. Return the status, or "passed" when it reaches the application."""
        sent = []

        async def app(scope, receive, send):
            sent.append("passed")

        async def send(message):
            sent.append(message.get("status"))

        headers = [] if header is None else [(b"authorization", header)]
        await RequirePassword(app, PASSWORD)({"type": kind, "path": path, "headers": headers}, None, send)
        return sent[0]

    async def test_lets_the_right_password_through(self):
        self.assertEqual("passed", await self.status(header=f"Bearer {PASSWORD}".encode()))

    async def test_refuses_anything_else(self):
        for header in (None, b"", b"Bearer ", b"Bearer wrong", PASSWORD.encode(), "Bearer é".encode("latin-1")):
            with self.subTest(header=header):
                self.assertEqual(401, await self.status(header=header))

    async def test_only_health_checks_and_startup_need_no_password(self):
        self.assertEqual("passed", await self.status(path="/health"))
        self.assertEqual("passed", await self.status(kind="lifespan"))
        self.assertEqual(401, await self.status(path="/health/../mcp"))

    async def test_refuses_to_start_with_a_missing_or_short_password(self):
        for password in ("", "short"):
            with self.subTest(password=password), self.assertRaises(ValueError):
                RequirePassword(None, password)


if __name__ == "__main__":
    unittest.main()
