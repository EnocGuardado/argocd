import base64
import unittest

from homelab_agents.github import GitHubError
from homelab_agents.reviews import Change, Reviews

HEAD = "a" * 40
PATCH = "@@ -1,2 +1,3 @@\n x = 1\n-y = 1\n+y = 2\n+    return x\n\\ No newline at end of file"


class FakeGitHub:
    def __init__(self, replies):
        self.replies = replies

    def __call__(self, method, path, body=None):
        assert method == "GET", f"a reviewer must not send {method}"
        try:
            return self.replies[path.removeprefix("/repos/me/app")]
        except KeyError:
            raise GitHubError("404: Not Found", status=404) from None


class ReviewsTest(unittest.TestCase):
    def setUp(self):
        self.reviews = Reviews("me/app", FakeGitHub({
            "/pulls/7": {"head": {"sha": HEAD}},
            f"/compare/main...{HEAD}": {"files": [
                {"filename": "app.py", "status": "modified", "patch": PATCH},
                {"filename": "logo.png", "status": "added"},
                {"filename": "old.py", "status": "removed", "patch": "@@ -1 +0,0 @@\n-x = 1"},
            ]},
            f"/git/trees/{HEAD}?recursive=1": {"tree": [
                {"type": "tree", "path": "tests"}, {"type": "blob", "path": "app.py"}]},
            f"/contents/app.py?ref={HEAD}": {"content": base64.encodebytes(b"x = 1\n").decode()},
        }))

    def test_finds_the_newest_commit(self):
        self.assertEqual(HEAD, self.reviews.newest(7))

    def test_lists_changed_text_files_with_their_new_lines(self):
        self.assertEqual([Change("app.py", frozenset({"y = 2", "return x"}))], self.reviews.changes(HEAD))

    def test_lists_and_reads_files_of_a_commit(self):
        self.assertEqual(["app.py"], self.reviews.list_files(HEAD))
        self.assertEqual("x = 1\n", self.reviews.read_file(HEAD, "app.py"))

    def test_refuses_anything_that_is_not_a_commit(self):
        for commit in ("main", "abc", f"{HEAD}/../x"):
            with self.subTest(commit), self.assertRaisesRegex(GitHubError, "commit"):
                self.reviews.read_file(commit, "app.py")


if __name__ == "__main__":
    unittest.main()
