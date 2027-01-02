"""The few GitHub operations a coding agent needs, limited to its own branches."""

import base64
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

Api = Callable[..., Any]  # (method, path, body=None) -> decoded response

OWN_BRANCH = re.compile(r"agent/[a-z0-9][a-z0-9-]*")
LOG_TAIL = 4000  # characters
NO_RESULTS = "NO RESULTS: no workflow has started for the newest commit."
RUNNING = "RUNNING: check again shortly."
TOO_LONG = timedelta(minutes=4)  # a normal run takes about one
# Free models forget points of a long request, and then report them as done. This comes at the moment they would finish.
COMPARE = (
    "\nBefore you reply: read your changed files and find, for every point of the request, the line that does it. "
    "A point without such a line is not done. Do it now, tests included, or name it as not done."
)
PASSED_TEST = re.compile(r"^.* \.\.\. ok\n", re.MULTILINE)
DIFF_FILE = re.compile(r"^--- (\S+)\n\+\+\+ ", re.MULTILINE)
STEP = re.compile(r"^(?=##\[group\]Run )", re.MULTILINE)  # the first line of each step in a job log
LOG_TIME = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ", re.MULTILINE)


class GitHubError(Exception):
    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


def http_api(read_token: Callable[[], str], base_url: str = "https://api.github.com") -> Api:
    """Call GitHub's REST API. The token is read for every request, because tokens of a GitHub App last one hour."""
    def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = None if body is None else json.dumps(body).encode()
        request = Request(base_url + path, data=data, method=method)
        request.add_header("Accept", "application/vnd.github+json")
        request.add_header("Content-Type", "application/json")
        # Job logs redirect to another host, which must not receive the token.
        request.add_unredirected_header("Authorization", f"Bearer {read_token()}")
        try:
            with urlopen(request, timeout=30) as response:
                text = response.read().decode(errors="replace")
                is_json = "json" in response.headers.get("Content-Type", "")
        except HTTPError as error:
            try:
                message = json.loads(error.read())["message"]
            except (ValueError, KeyError, TypeError):
                message = error.reason
            raise GitHubError(f"{error.code}: {message}", status=error.code) from error
        return json.loads(text) if is_json else text

    return call


def _end_of_failure(log: str) -> str:
    """The end of the log from the first failed step on, without passed tests and GitHub's own cleanup."""
    steps = STEP.split(LOG_TIME.sub("", log.replace("\r\n", "\n")).split("\nPost job cleanup.")[0])
    first = next((number for number, step in enumerate(steps) if "\n##[error]" in step), 0)
    report = PASSED_TEST.sub("", "".join(steps[first:]))
    cut, end = report[:-LOG_TAIL], report[-LOG_TAIL:]
    # A linter shows its corrections as a diff, which is of no use without the name of the file.
    files = DIFF_FILE.findall(cut)
    return f"(Shortened. This may start inside the diff of {files[-1]}.)\n{end}" if files else end


def _check_writable(branch: str, path: str = "") -> None:
    if not OWN_BRANCH.fullmatch(branch):
        raise GitHubError("Write only to a branch named agent/<lowercase-words-with-dashes>.")
    parts = path.split("/")
    if path and ("" in parts or ".." in parts or "." in parts or parts[0] == ".github"):
        raise GitHubError(f"Changing {path} is not allowed.")


class Repository:
    def __init__(self, name: str, api: Api, now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._owner = name.split("/")[0]
        self._root = f"/repos/{name}"
        self._api = api
        self._now = now

    def _head(self, branch: str) -> str:
        return self._api("GET", f"{self._root}/git/ref/heads/{quote(branch)}")["object"]["sha"]

    def code_version(self, branch: str) -> str:
        """The same for two commits exactly when all of their files are the same."""
        return self._api("GET", f"{self._root}/git/commits/{self._head(branch)}")["tree"]["sha"]

    def _get_file(self, branch: str, path: str) -> dict[str, Any]:
        return self._api("GET", f"{self._root}/contents/{quote(path)}?ref={quote(branch, safe='')}")

    def list_files(self, branch: str) -> list[str]:
        tree = self._api("GET", f"{self._root}/git/trees/{self._head(branch)}?recursive=1")["tree"]
        return [entry["path"] for entry in tree if entry["type"] == "blob"]

    def read_file(self, branch: str, path: str, offset: int = 1, limit: int | None = None) -> str:
        """Read a file, or `limit` lines of it from line `offset`, which counts from 1."""
        text = base64.b64decode(self._get_file(branch, path)["content"]).decode()
        if offset <= 1 and limit is None:
            return text
        # Not splitlines(): linters count only real line ends.
        lines = text.removesuffix("\n").split("\n")
        if offset > len(lines):
            raise GitHubError(f"{path} has only {len(lines)} lines.")
        start = max(offset, 1) - 1
        end = len(lines) if limit is None else start + max(limit, 1)
        return "".join(f"{line}\n" for line in lines[start:end])

    def save_file(self, branch: str, path: str, content: str, message: str) -> None:
        """Create or overwrite one file in one commit."""
        _check_writable(branch, path)
        # Models often leave out the last newline.
        if content and not content.endswith("\n"):
            content += "\n"
        body = {"branch": branch, "message": message, "content": base64.b64encode(content.encode()).decode()}
        try:
            body["sha"] = self._get_file(branch, path)["sha"]
        except GitHubError as error:
            if error.status != 404:
                raise
        self._api("PUT", f"{self._root}/contents/{quote(path)}", body)

    def replace_text(self, branch: str, path: str, old: str, new: str, message: str) -> None:
        """Change one place in a file, so that the model need not resend all of it."""
        content = self.read_file(branch, path)
        count = content.count(old) if old else 0
        if count == 0 and new.strip() and not content.endswith("\n") and content.endswith(new.rstrip("\n")):
            # The edit only adds the last newline, which looks like no change to a model.
            return self.save_file(branch, path, content, message)
        if count == 0 and new and new in content:
            raise GitHubError(f"The old text is not in {path}, but it already contains the new text. Was this edit made?")
        if count != 1:
            raise GitHubError(f"The old text was found {count} times in {path}; it must match exactly once.")
        self.save_file(branch, path, content.replace(old, new), message)

    def start_branch(self, branch: str) -> None:
        _check_writable(branch)
        self._api("POST", f"{self._root}/git/refs", {"ref": f"refs/heads/{branch}", "sha": self._head("main")})

    def open_pull_request(self, branch: str, title: str, body: str) -> str:
        """Open a draft for a person to review, or update the description of the open one.

        Its title stays, because models tend to rename it after their last small fix. Nothing here can merge it.
        """
        _check_writable(branch)
        pull = {"head": branch, "base": "main", "title": title, "body": body, "draft": True}
        try:
            return self._api("POST", f"{self._root}/pulls", pull)["html_url"]
        except GitHubError as error:
            # GitHub allows one open pull request per branch, and its message does not say so.
            query = f"state=open&base=main&head={quote(f'{self._owner}:{branch}', safe=':/')}"
            existing = self._api("GET", f"{self._root}/pulls?{query}") if error.status == 422 else []
            if not existing:
                raise
            self._api("PATCH", f"{self._root}/pulls/{existing[0]['number']}", {"body": body})
            return (
                f"Updated the description of {existing[0]['html_url']}. "
                f'Its title stays "{existing[0]["title"]}"; only the user can change it.'
            )

    def _untested(self, branch: str) -> str:
        """A warning when the branch changes code but no test, since old tests say nothing about new code."""
        files = self._api("GET", f"{self._root}/compare/main...{quote(branch)}")["files"]
        names = [file["filename"] for file in files]
        code = [name for name in names if name.endswith(".py") and not name.startswith("tests/")]
        if not code or any(name.startswith("tests/") for name in names):
            return ""
        return (
            f", but this branch changes {', '.join(code)} and no file in tests/. "
            "If the behaviour changed, add tests that fail without your change."
        )

    def test_results(self, branch: str) -> str:
        """Summarise GitHub Actions for the newest commit, with the end of each failed log."""
        runs = self._api("GET", f"{self._root}/actions/runs?head_sha={self._head(branch)}")["workflow_runs"]
        if not runs:
            return NO_RESULTS
        if any(run["status"] != "completed" for run in runs):
            # A run that waits for a machine is "queued", which says nothing about the code.
            started = [run.get("run_started_at") for run in runs if run["status"] == "in_progress"]
            if any(time and self._now() - datetime.fromisoformat(time) > TOO_LONG for time in started):
                return (
                    f"RUNNING for more than {TOO_LONG.seconds // 60} minutes, which is far too long. The code or a test "
                    "probably never ends. Look for a loop that cannot finish, fix it and check again."
                )
            return RUNNING
        failed = [run for run in runs if run["conclusion"] != "success"]
        if not failed:
            return f"PASSED{self._untested(branch)}{COMPARE}"
        jobs = {}
        for run in failed:
            for job in self._api("GET", f"{self._root}/actions/runs/{run['id']}/jobs")["jobs"]:
                if job["conclusion"] != "success":
                    # The same tests run for the push and for the pull request; one log is enough.
                    jobs.setdefault(job["name"], job["id"])
        report = ["FAILED"]
        for name in sorted(jobs, key=lambda name: name != "test"):  # the tests say most about the cause
            log = self._api("GET", f"{self._root}/actions/jobs/{jobs[name]}/logs")
            report.append(f"--- {name}\n{_end_of_failure(log)}")
        return "\n".join(report)
