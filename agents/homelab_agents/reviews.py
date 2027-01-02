"""Read a pull request, also as it was at an earlier commit. Nothing here can write."""

import re
from dataclasses import dataclass

from .github import Api, GitHubError, Repository

COMMIT = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True)
class Change:
    path: str
    new_lines: frozenset[str]  # without the spaces around them


def _check_commit(commit: str) -> str:
    if not COMMIT.fullmatch(commit):
        raise GitHubError("Name the commit by its 40 characters.")
    return commit


class Reviews:
    def __init__(self, name: str, api: Api) -> None:
        self._root = f"/repos/{name}"
        self._api = api
        self._files = Repository(name, api)

    def newest(self, pull_request: int) -> str:
        return self._api("GET", f"{self._root}/pulls/{pull_request}")["head"]["sha"]

    def changes(self, commit: str) -> list[Change]:
        """The text files that differ from main. Deleted files and pictures are left out."""
        files = self._api("GET", f"{self._root}/compare/main...{_check_commit(commit)}")["files"]
        return [
            Change(file["filename"], frozenset(
                line[1:].strip() for line in file["patch"].split("\n") if line.startswith("+")))
            for file in files if file["status"] != "removed" and "patch" in file
        ]

    def list_files(self, commit: str) -> list[str]:
        tree = self._api("GET", f"{self._root}/git/trees/{_check_commit(commit)}?recursive=1")["tree"]
        return [entry["path"] for entry in tree if entry["type"] == "blob"]

    def read_file(self, commit: str, path: str) -> str:
        return self._files.read_file(_check_commit(commit), path)
