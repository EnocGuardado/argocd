import base64
import unittest
from datetime import UTC, datetime

from homelab_agents.github import GitHubError, Repository


class FakeGitHub:
    """Answers API calls from a table and records every call that changes something."""

    def __init__(self, **files):
        self.files = {"README.md": "hello\n", **files}
        self.replies = {}
        self.refusal = None
        self.writes = []

    def __call__(self, method, path, body=None):
        path = path.removeprefix("/repos/me/app")
        if method != "GET":
            self.writes.append((method, path, body))
            if self.refusal and method == "POST":
                raise self.refusal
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

    def test_reads_a_range_of_lines(self):
        repository = Repository("me/app", FakeGitHub(**{"a.py": "one\ntwo\nthree\nfour\n"}))

        self.assertEqual("two\nthree\n", repository.read_file("main", "a.py", offset=2, limit=2))
        self.assertEqual("four\n", repository.read_file("main", "a.py", offset=4))
        with self.assertRaisesRegex(GitHubError, "has only 4 lines"):
            repository.read_file("main", "a.py", offset=5)

    def test_identifies_the_code_of_a_branch_by_its_content(self):
        github = FakeGitHub()
        github.replies["/git/commits/abc123"] = {"sha": "abc123", "tree": {"sha": "tree1"}}

        self.assertEqual("tree1", Repository("me/app", github).code_version("agent/web"))


class WriteTest(unittest.TestCase):
    def setUp(self):
        self.github = FakeGitHub()
        self.repository = Repository("me/app", self.github)

    def test_creates_and_updates_files_on_its_own_branch(self):
        self.repository.save_file("agent/web", "new.py", "x = 1\n", "feat: add x")
        self.repository.save_file("agent/web", "README.md", "bye\n", "docs: update")

        (_, new_path, created), (_, _, updated) = self.github.writes
        self.assertEqual("/contents/new.py", new_path)
        self.assertEqual("agent/web", created["branch"])
        self.assertEqual(b"x = 1\n", base64.b64decode(created["content"]))
        self.assertNotIn("sha", created)
        self.assertEqual("old", updated["sha"])

    def test_ends_every_file_with_a_newline(self):
        for content, saved in [("x = 1", b"x = 1\n"), ("x = 1\n", b"x = 1\n"), ("", b"")]:
            with self.subTest(content):
                self.repository.save_file("agent/web", "new.py", content, "feat: add x")

                self.assertEqual(saved, base64.b64decode(self.github.writes[-1][2]["content"]))

    def test_refuses_to_write_outside_its_own_branches(self):
        for branch in ["main", "feat/other", "agent/", "agent/../main"]:
            with self.subTest(branch), self.assertRaisesRegex(GitHubError, "agent/"):
                self.repository.save_file(branch, "a.py", "", "msg")
        self.assertEqual([], self.github.writes)

    def test_refuses_to_change_workflows(self):
        for path in [".github/workflows/ci.yaml", "/.github/x", "a/../.github/x"]:
            with self.subTest(path), self.assertRaisesRegex(GitHubError, "not allowed"):
                self.repository.save_file("agent/web", path, "", "msg")
        self.assertEqual([], self.github.writes)

    def test_replaces_text_that_occurs_once(self):
        self.github.files["a.py"] = "x = 1\ny = 1\n"

        self.repository.replace_text("agent/web", "a.py", "x = 1", "x = 2", "fix: x")

        self.assertEqual(b"x = 2\ny = 1\n", base64.b64decode(self.github.writes[0][2]["content"]))

    def test_refuses_an_ambiguous_or_missing_replacement(self):
        self.github.files["a.py"] = "x = 1\ny = 1\n"
        for old, count in [("= 1", 2), ("z", 0)]:
            with self.subTest(old), self.assertRaisesRegex(GitHubError, f"found {count} times"):
                self.repository.replace_text("agent/web", "a.py", old, "new", "msg")
        self.assertEqual([], self.github.writes)

    def test_adds_a_missing_last_newline_when_the_new_text_is_already_there(self):
        self.github.files["old.py"] = "x = 1"

        self.repository.replace_text("agent/web", "old.py", "-x = 1", "x = 1\n", "style: end with a newline")

        self.assertEqual(b"x = 1\n", base64.b64decode(self.github.writes[-1][2]["content"]))

    def test_says_when_an_edit_is_already_in_place(self):
        self.github.files["a.py"] = "x = 2\ny = 1\n"

        with self.assertRaisesRegex(GitHubError, "already contains the new text"):
            self.repository.replace_text("agent/web", "a.py", "x = 1", "x = 2", "fix: x")
        self.assertEqual([], self.github.writes)

    def test_a_missing_last_newline_does_not_hide_a_missed_edit(self):
        self.github.files["old.py"] = "x = 2\ny = 1"

        with self.assertRaisesRegex(GitHubError, "already contains the new text"):
            self.repository.replace_text("agent/web", "old.py", "x = 1", "x = 2", "fix: x")
        self.assertEqual([], self.github.writes)

    def test_starts_a_branch_from_main(self):
        self.repository.start_branch("agent/web")

        self.assertEqual(
            [("POST", "/git/refs", {"ref": "refs/heads/agent/web", "sha": "abc123"})], self.github.writes
        )
        with self.assertRaises(GitHubError):
            self.repository.start_branch("main")

    def test_opens_a_draft_pull_request_against_main(self):
        url = self.repository.open_pull_request("agent/web", "feat: web page", "Adds a page.")

        self.assertEqual("https://github.com/me/app/pull/7", url)
        _, path, body = self.github.writes[0]
        self.assertEqual("/pulls", path)
        self.assertEqual((True, "main", "agent/web"), (body["draft"], body["base"], body["head"]))


    def test_keeps_the_title_when_the_branch_already_has_a_pull_request(self):
        self.github.refusal = GitHubError("422: Validation Failed", status=422)
        self.github.replies["/pulls?state=open&base=main&head=me:agent/web"] = [
            {"html_url": "https://github.com/me/app/pull/3", "number": 3, "title": "feat: web page"}
        ]

        reply = self.repository.open_pull_request("agent/web", "Fix review comments", "Adds a page.")

        self.assertEqual(
            "Updated the description of https://github.com/me/app/pull/3. "
            'Its title stays "feat: web page"; only the user can change it.',
            reply,
        )
        self.assertEqual(("PATCH", "/pulls/3", {"body": "Adds a page."}), self.github.writes[-1])

    def test_reports_why_a_pull_request_was_refused(self):
        self.github.refusal = GitHubError("422: Validation Failed", status=422)
        self.github.replies["/pulls?state=open&base=main&head=me:agent/web"] = []

        with self.assertRaisesRegex(GitHubError, "422"):
            self.repository.open_pull_request("agent/web", "feat: web page", "Adds a page.")


class ResultsTest(unittest.TestCase):
    def results(self, *runs, jobs=(), log="", changed=()):
        github = FakeGitHub()
        github.replies["/compare/main...agent/web"] = {"files": [{"filename": name} for name in changed]}
        github.replies["/actions/runs?head_sha=abc123"] = {"workflow_runs": list(runs)}
        github.replies["/actions/runs/5/jobs"] = {"jobs": list(jobs)}
        github.replies["/actions/jobs/9/logs"] = log
        return Repository("me/app", github).test_results("agent/web")

    def test_says_when_tests_passed_or_are_not_finished(self):
        self.assertIn("PASSED", self.results({"id": 5, "status": "completed", "conclusion": "success"}))
        self.assertIn("RUNNING", self.results({"id": 5, "status": "in_progress", "conclusion": None}))
        self.assertIn("NO RESULTS", self.results())

    def test_asks_to_compare_with_the_request_only_once_the_checks_pass(self):
        passed = self.results({"id": 5, "status": "completed", "conclusion": "success"})
        running = self.results({"id": 5, "status": "in_progress", "conclusion": None})

        self.assertIn("every point of the request", passed)
        self.assertNotIn("every point of the request", running)

    def test_says_when_code_changed_without_a_test(self):
        run = {"id": 5, "status": "completed", "conclusion": "success"}
        for changed, warns in [
            (["mathprep/web.py"], True),
            (["mathprep/web.py", "README.md"], True),
            (["mathprep/web.py", "tests/test_web.py"], False),
            (["README.md"], False),
        ]:
            with self.subTest(changed):
                report = self.results(run, changed=changed)

                self.assertTrue(report.startswith("PASSED"))
                self.assertEqual(warns, "mathprep/web.py" in report)

    def test_warns_when_the_tests_seem_to_hang(self):
        for started, hangs in [("2026-12-31T10:01:00Z", False), ("2026-12-31T09:55:00Z", True)]:
            with self.subTest(started):
                github = FakeGitHub()
                run = {"id": 5, "status": "in_progress", "conclusion": None, "run_started_at": started}
                github.replies["/actions/runs?head_sha=abc123"] = {"workflow_runs": [run]}
                now = datetime(2026, 12, 31, 10, 2, tzinfo=UTC)

                report = Repository("me/app", github, now=lambda: now).test_results("agent/web")

                self.assertTrue(report.startswith("RUNNING"))
                self.assertEqual(hangs, "never ends" in report)

    def test_does_not_call_a_run_that_waits_for_a_machine_hanging(self):
        run = {"id": 5, "status": "queued", "conclusion": None, "run_started_at": "2020-01-01T00:00:00Z"}

        self.assertEqual("RUNNING: check again shortly.", self.results(run))

    def test_shows_the_end_of_the_log_of_a_failed_job(self):
        run = {"id": 5, "status": "completed", "conclusion": "failure"}
        job = {"id": 9, "name": "test", "conclusion": "failure"}

        report = self.results(run, jobs=[job], log="start\n" + "noise\n" * 5000 + "AssertionError: 4 != 5\n")

        self.assertIn("FAILED", report)
        self.assertIn("AssertionError: 4 != 5", report)
        self.assertNotIn("start", report)

    def test_names_the_file_when_the_start_of_its_diff_is_cut_off(self):
        run = {"id": 5, "status": "completed", "conclusion": "failure"}
        job = {"id": 9, "name": "lint", "conclusion": "failure"}
        log = "--- a.py\n+++ a.py\n-import b\n--- b.py\n+++ b.py\n" + "-import c\n" * 1000 + "Would fix 2 errors.\n"

        report = self.results(run, jobs=[job], log=log)

        self.assertIn("b.py", report)
        self.assertNotIn("a.py", report)

    def test_leaves_out_the_cleanup_after_the_failed_step(self):
        run = {"id": 5, "status": "completed", "conclusion": "failure"}
        job = {"id": 9, "name": "test", "conclusion": "failure"}
        time = "2026-12-27T21:45:41.1234567Z "
        cleanup = f"{time}Post job cleanup.\n" + f"{time}[command]/usr/bin/git config --local\n" * 200

        report = self.results(run, jobs=[job], log=f"{time}AssertionError: 4 != 5\n{cleanup}")

        self.assertIn("\nAssertionError: 4 != 5", report)
        self.assertNotIn("git config", report)

    def test_leaves_out_the_steps_before_the_failed_one(self):
        run = {"id": 5, "status": "completed", "conclusion": "failure"}
        job = {"id": 9, "name": "lint", "conclusion": "failure"}
        log = (
            "##[group]Run actions/checkout@v7\n##[endgroup]\n##[group]Removing auth\n##[endgroup]\n"
            "##[group]Run pip install ruff\n##[endgroup]\nSuccessfully installed ruff\n"
            "##[group]Run ruff check\n##[endgroup]\na.py:1:1: I001 Import block is un-sorted\n"
            "##[error]Process completed with exit code 1.\n"
            "##[group]Run ruff check --diff\n##[endgroup]\n--- a.py\n+++ a.py\n"
            "##[error]Process completed with exit code 1.\n"
        )

        report = self.results(run, jobs=[job], log=log)

        self.assertNotIn("Removing auth", report)
        self.assertNotIn("Successfully installed", report)
        self.assertIn("I001 Import block is un-sorted", report)
        self.assertIn("--- a.py\n+++ a.py", report)

    def test_leaves_out_the_tests_that_passed(self):
        run = {"id": 5, "status": "completed", "conclusion": "failure"}
        job = {"id": 9, "name": "test", "conclusion": "failure"}
        log = "test_a (tests.A.test_a) ... ok\ntest_b (tests.A.test_b) ... FAIL\nAssertionError: 4 != 5\n"

        report = self.results(run, jobs=[job], log=log)

        self.assertNotIn("test_a", report)
        self.assertIn("test_b (tests.A.test_b) ... FAIL\nAssertionError: 4 != 5", report)

    def test_shows_each_failed_job_once_and_the_tests_first(self):
        github = FakeGitHub()
        failure = {"status": "completed", "conclusion": "failure"}
        github.replies["/actions/runs?head_sha=abc123"] = {"workflow_runs": [{"id": n, **failure} for n in (1, 2, 3)]}
        # The tests run twice: for the push and for the pull request.
        for number, name in [(1, "build"), (2, "test"), (3, "test")]:
            github.replies[f"/actions/runs/{number}/jobs"] = {"jobs": [{"id": number, "name": name, **failure}]}
            github.replies[f"/actions/jobs/{number}/logs"] = f"log of {name}\n"

        report = Repository("me/app", github).test_results("agent/web")

        self.assertEqual("FAILED\n--- test\nlog of test\n\n--- build\nlog of build\n", report)


if __name__ == "__main__":
    unittest.main()
