"""Read a pull request, also as it was at an earlier commit. Nothing here can write."""

import re

from .github import Api, GitHubError, Repository

COMMIT = re.compile(r"[0-9a-f]{40}")


def _check_commit(commit: str) -> str:
    if not COMMIT.fullmatch(commit):
        raise GitHubError("Name the commit by its 40 characters, as read_changes shows it.")
    return commit


class Reviews:
    def __init__(self, name: str, api: Api) -> None:
        self._root = f"/repos/{name}"
        self._api = api
        self._files = Repository(name, api)

    def changes(self, pull_request: int, commit: str = "") -> str:
        """Every change against main, up to the newest commit or the given one."""
        head = commit or self._api("GET", f"{self._root}/pulls/{pull_request}")["head"]["sha"]
        files = self._api("GET", f"{self._root}/compare/main...{_check_commit(head)}")["files"]
        report = [f"Commit {head}"]
        for file in files:
            counts = f"{file['status']}, +{file['additions']} -{file['deletions']}"
            patch = file.get("patch", "(GitHub shows no diff for this file)")
            report.append(f"=== {file['filename']} ({counts})\n{patch}")
        return "\n".join(report)

    def list_files(self, commit: str) -> list[str]:
        tree = self._api("GET", f"{self._root}/git/trees/{_check_commit(commit)}?recursive=1")["tree"]
        return [entry["path"] for entry in tree if entry["type"] == "blob"]

    def read_file(self, commit: str, path: str, offset: int = 1, limit: int | None = None) -> str:
        return self._files.read_file(_check_commit(commit), path, offset, limit)

    def find(self, commit: str, path: str, quote: str) -> str:
        """Return where the quote stands. A finding without a real quote is often made up by the model."""
        text, quote = self.read_file(commit, path), quote.strip()
        starts = [match.start() for match in re.finditer(re.escape(quote), text)] if quote else []
        if not starts:
            raise GitHubError(f"This text is not in {path}. Copy it exactly from read_file, without + or - in front.")
        return ", ".join(f"{path}:{text.count(chr(10), 0, start) + 1}" for start in starts)
