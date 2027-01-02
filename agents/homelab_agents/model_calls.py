"""Log which model answered each call, how long it took and how many tokens it used. Never logs the chat itself."""

import logging
import time
from collections.abc import Callable, Mapping
from contextvars import ContextVar
from typing import Any

logger = logging.getLogger(__name__)
_current: ContextVar["ModelCall | None"] = ContextVar("model_call", default=None)


class ModelCall:
    def __init__(self, chat: str, clock: Callable[[], float] = time.monotonic) -> None:
        self.usage: Mapping[str, Any] = {}
        self.headers: Mapping[str, str] = {}
        self._chat = chat
        self._clock = clock
        self._began = clock()
        _current.set(self)

    def end(self, error: BaseException | None = None) -> None:
        fields = {
            "chat": self._chat,
            "result": type(error).__name__ if error else "ok",
            "model": self.headers.get("x-routed-via", "unknown"),
            "seconds": f"{self._clock() - self._began:.1f}",
            "tokens_in": self.usage.get("input_token_count", "unknown"),
            "tokens_out": self.usage.get("output_token_count", "unknown"),
        }
        if failed := self.headers.get("x-fallback-attempts"):
            fields["failed_before"] = failed
            fields["trail"] = f'"{self.headers.get("x-fallback-trail", "")}"'
        logger.info("model_call %s", " ".join(f"{name}={value}" for name, value in fields.items()))


async def note_response(response: Any) -> None:
    """Hook for the HTTP client, which alone sees the headers of FreeLLMAPI."""
    if call := _current.get():
        call.headers = response.headers
