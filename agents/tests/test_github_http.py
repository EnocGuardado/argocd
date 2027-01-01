import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from homelab_agents.github import GitHubError, http_api


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.seen[self.path] = self.headers.get("Authorization")
        if self.path == "/logs":
            self.send_response(302)
            self.send_header("Location", "/storage")
            self.end_headers()
        elif self.path == "/storage":
            self.reply(200, "text/plain", b"log text")
        else:
            self.reply(404, "application/json", b'{"message": "Not Found"}')

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.reply(201, "application/json", json.dumps({"echo": json.loads(body)}).encode())

    def reply(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class HttpApiTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.seen = {}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.token = "secret"
        self.api = http_api(lambda: self.token, f"http://127.0.0.1:{self.server.server_port}")

    def test_sends_and_decodes_json(self):
        self.assertEqual({"echo": {"a": 1}}, self.api("POST", "/x", {"a": 1}))

    def test_does_not_send_the_token_to_a_redirect_target(self):
        self.assertEqual("log text", self.api("GET", "/logs"))
        self.assertEqual({"/logs": "Bearer secret", "/storage": None}, self.server.seen)

    def test_uses_a_token_that_was_renewed_after_the_start(self):
        self.api("GET", "/logs")
        self.token = "renewed"
        self.api("GET", "/logs")

        self.assertEqual("Bearer renewed", self.server.seen["/logs"])

    def test_reports_the_status_and_message_of_an_error(self):
        with self.assertRaisesRegex(GitHubError, "404: Not Found") as caught:
            self.api("GET", "/missing")
        self.assertEqual(404, caught.exception.status)


if __name__ == "__main__":
    unittest.main()
