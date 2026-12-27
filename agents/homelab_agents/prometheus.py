"""Read-only client for the Prometheus HTTP query API."""

import json
from collections.abc import Callable
from urllib.parse import urlencode
from urllib.request import urlopen

Sample = tuple[dict[str, str], float]


def _http_get(url: str) -> str:
    with urlopen(url, timeout=15) as response:
        return response.read().decode()


class Prometheus:
    def __init__(self, base_url: str, fetch: Callable[[str], str] = _http_get) -> None:
        self._base_url = base_url.rstrip("/")
        self._fetch = fetch

    def query(self, promql: str) -> list[Sample]:
        """Run an instant query that returns a vector."""
        body = self._fetch(f"{self._base_url}/api/v1/query?{urlencode({'query': promql})}")
        data = json.loads(body)["data"]
        if data["resultType"] != "vector":
            raise ValueError(f"expected an instant vector, got a {data['resultType']}")
        return [(item["metric"], float(item["value"][1])) for item in data["result"]]
