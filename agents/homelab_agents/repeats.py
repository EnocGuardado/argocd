"""Notice when an agent keeps making the same failing call."""

from collections.abc import Hashable

FAILED = "Failed: "  # how a tool reply reports an error
LIMIT = 3


class RepeatedFailures:
    """Counts identical failed calls in a row. Any other call or a success starts again."""

    def __init__(self) -> None:
        self._last: Hashable = None
        self._count = 0

    def check(self, call: Hashable, reply: str) -> str:
        """Return the reply, with an instruction to stop once the call has failed too often."""
        if not reply.startswith(FAILED):
            self._last, self._count = None, 0
            return reply
        self._count = self._count + 1 if call == self._last else 1
        self._last = call
        if self._count < LIMIT:
            return reply
        return (
            f"{reply}\nSTOP: this exact call has failed {self._count} times in a row. Do not make it again. "
            "Call no more tools. Tell the user what failed and what is already done."
        )
