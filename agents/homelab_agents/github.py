"""The few GitHub operations a coding agent needs, limited to its own branches."""

import base64
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

Api = Callable[..., Any]  # (method, path, body=None) -> decoded response

OWN_BRANCH = re.compile(r"agent/[a-z0-9][a-z0-9-]*")
LOG_TAIL = 4000  # characters


class GitHubError(Exception):
    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


def _check_writable(branch: str, path: str = "") -> None:
    if not OWN_BRANCH.fullmatch(branch):
        raise GitHubError("Write only to a branch named agent/<lowercase-words-with-dashes>.")
    parts = path.split("/")
    if path and ("" in parts or ".." in parts or "." in parts or parts[0] == ".github"):
        raise GitHubError(f"Changing {path} is not allowed.")


class Repository:
    def __init__(self, name: str, api: Api) -> None:
        self._root = f"/repos/{name}"
        self._api = api

    def _head(self, branch: str) -> str:
        return self._api("GET", f"{self._root}/git/ref/heads/{quote(branch)}")["object"]["sha"]

    def _get_file(self, branch: str, path: str) -> dict[str, Any]:
        return self._api("GET", f"{self._root}/contents/{quote(path)}?ref={quote(branch, safe='')}")

    def list_files(self, branch: str) -> list[str]:
        tree = self._api("GET", f"{self._root}/git/trees/{self._head(branch)}?recursive=1")["tree"]
        return [entry["path"] for entry in tree if entry["type"] == "blob"]

    def read_file(self, branch: str, path: str) -> str:
        return base64.b64decode(self._get_file(branch, path)["content"]).decode()

    def save_file(self, branch: str, path: str, content: str, message: str) -> None:
        """Create or overwrite one file in one commit."""
        _check_writable(branch, path)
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
        if count != 1:
            raise GitHubError(f"The old text was found {count} times in {path}; it must match exactly once.")
        self.save_file(branch, path, content.replace(old, new), message)

    def start_branch(self, branch: str) -> None:
        _check_writable(branch)
        self._api("POST", f"{self._root}/git/refs", {"ref": f"refs/heads/{branch}", "sha": self._head("main")})

    def open_pull_request(self, branch: str, title: str, body: str) -> str:
        """Open a draft for a person to review. Nothing here can merge it."""
        _check_writable(branch)
        pull = {"head": branch, "base": "main", "title": title, "body": body, "draft": True}
        return self._api("POST", f"{self._root}/pulls", pull)["html_url"]

    def test_results(self, branch: str) -> str:
        """Summarise GitHub Actions for the newest commit, with the end of each failed log."""
        runs = self._api("GET", f"{self._root}/actions/runs?head_sha={self._head(branch)}")["workflow_runs"]
        if not runs:
            return "NO RESULTS: no workflow has started for the newest commit."
        if any(run["status"] != "completed" for run in runs):
            return "RUNNING: check again shortly."
        failed = [run for run in runs if run["conclusion"] != "success"]
        if not failed:
            return "PASSED"
        report = ["FAILED"]
        for run in failed:
            for job in self._api("GET", f"{self._root}/actions/runs/{run['id']}/jobs")["jobs"]:
                if job["conclusion"] != "success":
                    log = self._api("GET", f"{self._root}/actions/jobs/{job['id']}/logs")
                    report.append(f"--- {job['name']}\n{log[-LOG_TAIL:]}")
        return "\n".join(report)
