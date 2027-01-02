"""Notice when an agent is stuck: the same failing call, or tests that keep failing."""

import asyncio
from collections.abc import Callable, Hashable

from .github import GitHubError

FAILED = "Failed: "  # how a tool reply reports an error
LIMIT = 3
ATTEMPTS = 5  # versions of the code; free models often need a few tries, because they cannot run it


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


    async def attempt(self, action: Callable[..., object], *args: str | int | None) -> str:
        """Run the work of a tool and return its reply. An error becomes a reply that the model can act on."""
        try:
            result = await asyncio.to_thread(action, *args)
        except (GitHubError, OSError, ValueError) as error:
            reply = f"{FAILED}{error}"
        else:
            reply = "Done" if result is None else str(result)
        return self.check((action, args), reply)


class FailedAttempts:
    """Remembers, for each branch, which versions of the code failed the tests."""

    def __init__(self) -> None:
        self._failed: dict[str, list[str]] = {}

    def check(self, branch: str, version: str, results: str) -> str:
        """Return the test results, with a warning when the agent goes in circles or should stop."""
        if results.startswith("PASSED"):
            self._failed.pop(branch, None)
        if not results.startswith("FAILED"):
            return results
        failed = self._failed.setdefault(branch, [])
        if failed and failed[-1] == version:
            return (
                f"{results}\nNOTE: the code has not changed since the last check, so your last edit was not saved. "
                "Change files with edit_file or save_file, and look for \"Done\" in the reply."
            )
        if version in failed:
            results += (
                f"\nNOTE: this is exactly the same code as attempt {failed.index(version) + 1}, which failed too. "
                "Do not go back and forth. Look for a different cause."
            )
        failed.append(version)
        if len(failed) < ATTEMPTS:
            return results
        del self._failed[branch]  # the user decides how to go on; that is a new start
        return (
            f"{results}\nSTOP: {ATTEMPTS} versions of the code have failed. Call no more tools. "
            "Tell the user which test fails, what you tried and what you think the cause is."
        )
