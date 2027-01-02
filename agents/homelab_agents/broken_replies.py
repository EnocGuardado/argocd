"""Connect the retries to Agent Framework and FreeLLMAPI."""

import asyncio
import hashlib
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from typing import Any

from agent_framework import ChatContext, ChatMiddleware, ChatResponse, ChatResponseUpdate, Message, ResponseStream
from agent_framework.openai import OpenAIChatCompletionClient
from openai import APIConnectionError, AsyncOpenAI, DefaultAsyncHttpxClient

from .model_calls import ModelCall, note_response
from .retries import complete_reply

WAIT = 5  # seconds before asking again


def logged_client(model: str, **options: Any) -> OpenAIChatCompletionClient:
    """A client whose calls appear in the log with the model that FreeLLMAPI chose."""
    http = DefaultAsyncHttpxClient(event_hooks={"response": [note_response]})
    return OpenAIChatCompletionClient(model=model, async_client=AsyncOpenAI(http_client=http, **options))


def broke_off(error: Exception, started: bool) -> bool:
    """Tell a broken reply from a refused request.

    FreeLLMAPI switches models by itself until a reply starts. After that it can only report a stream_error.
    """
    cause = error.__cause__  # the framework wraps the errors of the OpenAI client
    if getattr(cause, "type", None) == "stream_error":
        return True
    return started and isinstance(cause, APIConnectionError)


class RetryBrokenReplies(ChatMiddleware):
    """Repeats a model call whose reply broke off. Text appears once the reply is complete, not word by word."""

    def __init__(self) -> None:
        self._breaks: dict[str, int] = {}  # per chat

    async def process(self, context: ChatContext, call_next: Callable[[], Awaitable[None]]) -> None:
        if not context.stream:
            await call_next()
            return
        chat = _chat_id(context.messages)

        async def call() -> ResponseStream[ChatResponseUpdate, ChatResponse]:
            # FreeLLMAPI keeps a chat on the last model that worked, even after that model breaks a reply.
            # A new session ID makes it choose again. The chat keeps the ID, or it would return to the old model.
            if breaks := self._breaks.get(chat):
                context.kwargs["extra_headers"] = {"x-session-id": f"{chat}-{breaks}"}
            await call_next()
            return context.result

        async def attempt() -> AsyncIterator[ChatResponseUpdate]:
            nonlocal reply
            record, problem = ModelCall(chat), None
            try:
                stream, reply = reply or await call(), None
                async with stream:
                    async for update in stream:
                        for content in update.contents:
                            if content.type == "usage":
                                record.usage = content.usage_details
                        yield update
            except BaseException as error:  # also a stopped task
                problem = error
                raise
            finally:
                record.end(problem)

        async def wait() -> None:
            self._breaks[chat] = self._breaks.get(chat, 0) + 1
            await asyncio.sleep(WAIT)

        async def updates() -> AsyncIterator[ChatResponseUpdate]:
            for update in await complete_reply(attempt, broke_off, wait):
                yield update

        reply = await call()
        context.result = ResponseStream(updates(), finalizer=ChatResponse.from_updates)


def _chat_id(messages: Sequence[Message]) -> str:
    """Identify a chat by its first user message, as FreeLLMAPI does."""
    first = next((message.text for message in messages if message.role == "user"), "")
    return hashlib.sha256(first.encode()).hexdigest()[:16]
