import base64
import unittest

from homelab_agents.github import GitHubError, Repository


class FakeGitHub:
    """Answers API calls from a table and records every call that changes something."""

    def __init__(self, **files):
        self.files = {"README.md": "hello\n", **files}
        self.replies = {}
        self.writes = []

    def __call__(self, method, path, body=None):
        path = path.removeprefix("/repos/me/app")
        if method != "GET":
            self.writes.append((method, path, body))
            return {"html_url": "https://github.com/me/app/pull/7"}
        if path in self.replies:
            return self.replies[path]
        if path.startswith("/git/ref/heads/"):
            return {"object": {"sha": "abc123"}}
        if path == "/git/trees/abc123?recursive=1":
            return {"tree": [{"type": "tree", "path": "src"}, *({"type": "blob", "path": f} for f in self.files)]}
        name = path.removeprefix("/contents/").split("?")[0]
        if name in self.files:
            return {"sha": "old", "content": base64.encodebytes(self.files[name].encode()).decode()}
        raise GitHubError("404: Not Found", status=404)


class ReadTest(unittest.TestCase):
    def test_lists_and_reads_files(self):
        repository = Repository("me/app", FakeGitHub())

        self.assertEqual(["README.md"], repository.list_files("main"))
        self.assertEqual("hello\n", repository.read_file("main", "README.md"))


if __name__ == "__main__":
    unittest.main()
