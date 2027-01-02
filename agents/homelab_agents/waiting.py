"""Wait for GitHub Actions inside one tool call, so that the model is not asked again only to wait."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from .github import NO_RESULTS, RUNNING

FIRST = 30  # seconds; each workflow of a new commit must have appeared, or the result would leave one out
EVERY = 10
LIMIT = 600

logger = logging.getLogger(__name__)


async def wait_for_result(
    check: Callable[[], Awaitable[str]], sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
) -> str:
    """Return the first reply that is a result, or the last one when the time is up."""
    await sleep(FIRST)
    waited = FIRST
    while (reply := await check()) in (RUNNING, NO_RESULTS) and waited + EVERY <= LIMIT:
        await sleep(EVERY)
        waited += EVERY
    logger.info("check_tests result=%s waited=%ds", reply.split(maxsplit=1)[0].strip(",:"), waited)
    return reply
