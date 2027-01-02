import base64
import unittest

from homelab_agents.github import GitHubError
from homelab_agents.reviews import Reviews

HEAD, EARLIER = "a" * 40, "b" * 40


class FakeGitHub:
    def __init__(self, replies):
        self.replies = replies

    def __call__(self, method, path, body=None):
        assert method == "GET", f"a reviewer must not send {method}"
        try:
            return self.replies[path.removeprefix("/repos/me/app")]
        except KeyError:
            raise GitHubError("404: Not Found", status=404) from None


def changed(name, patch=None):
    file = {"filename": name, "status": "modified", "additions": 1, "deletions": 0}
    return {"files": [file | ({"patch": patch} if patch else {})]}


class ReviewsTest(unittest.TestCase):
    def setUp(self):
        text = base64.encodebytes(b"x = 1\ny = 2\n    return x\nz = 2\n").decode()
        self.reviews = Reviews("me/app", FakeGitHub({
            "/pulls/7": {"head": {"sha": HEAD}},
            f"/compare/main...{HEAD}": changed("app.py", "@@ -1 +1 @@\n+x = 1"),
            f"/compare/main...{EARLIER}": changed("logo.png"),
            f"/git/trees/{HEAD}?recursive=1": {"tree": [
                {"type": "tree", "path": "tests"}, {"type": "blob", "path": "app.py"}]},
            f"/contents/app.py?ref={HEAD}": {"content": text},
        }))

    def test_shows_the_changes_of_the_newest_commit(self):
        report = self.reviews.changes(7)

        self.assertIn(f"Commit {HEAD}", report)
        self.assertIn("=== app.py (modified, +1 -0)\n@@ -1 +1 @@\n+x = 1", report)

    def test_shows_the_changes_up_to_an_earlier_commit(self):
        report = self.reviews.changes(7, EARLIER)

        self.assertIn(f"Commit {EARLIER}", report)
        self.assertIn("=== logo.png (modified, +1 -0)\n(GitHub shows no diff for this file)", report)

    def test_lists_and_reads_files_of_a_commit(self):
        self.assertEqual(["app.py"], self.reviews.list_files(HEAD))
        self.assertEqual("y = 2\n", self.reviews.read_file(HEAD, "app.py", 2, 1))

    def test_finds_the_line_of_a_quote(self):
        self.assertEqual("app.py:3", self.reviews.find(HEAD, "app.py", "return x"))
        self.assertEqual("app.py:2", self.reviews.find(HEAD, "app.py", "y = 2\n    return x\n"))
        self.assertEqual("app.py:2, app.py:4", self.reviews.find(HEAD, "app.py", "= 2"))

    def test_refuses_a_quote_that_is_not_in_the_file(self):
        for quote in ("y = 3", "  \n"):
            with self.subTest(quote), self.assertRaisesRegex(GitHubError, "not in app.py"):
                self.reviews.find(HEAD, "app.py", quote)

    def test_refuses_anything_that_is_not_a_commit(self):
        for commit in ("main", "abc", f"{HEAD}/../x"):
            with self.subTest(commit), self.assertRaisesRegex(GitHubError, "commit"):
                self.reviews.read_file(commit, "app.py")


if __name__ == "__main__":
    unittest.main()
