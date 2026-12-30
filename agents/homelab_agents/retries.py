"""Ask again when a reply breaks off halfway."""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable

RETRIES = 2  # per model call

logger = logging.getLogger(__name__)


async def complete_reply[T](
    attempt: Callable[[], AsyncIterator[T]],
    broke_off: Callable[[Exception, bool], bool],
    wait: Callable[[], Awaitable[None]],
) -> list[T]:
    """Return all pieces of the first reply that arrives completely.

    Holding the pieces back until then keeps a broken reply out of the chat, and away from the tools.
    broke_off gets the error and whether the reply had started. Any other error is raised at once.
    """
    retries = 0
    while True:
        pieces: list[T] = []
        try:
            async for piece in attempt():
                pieces.append(piece)
            return pieces
        except Exception as error:
            if retries == RETRIES or not broke_off(error, bool(pieces)):
                raise
            retries += 1
            logger.warning("Reply broke off, retry %d of %d: %s", retries, RETRIES, error)
        await wait()
