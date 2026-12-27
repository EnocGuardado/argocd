"""The few GitHub operations a coding agent needs, limited to its own branches."""

import base64
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

Api = Callable[..., Any]  # (method, path, body=None) -> decoded response


class GitHubError(Exception):
    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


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
