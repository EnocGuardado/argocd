"""An agent that compares a pull request with its request. It can only read."""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable

from agent_framework import (
    Agent,
    ChatContext,
    ChatMiddleware,
    ChatResponse,
    ChatResponseUpdate,
    Content,
    ResponseStream,
)
from agent_framework.exceptions import ChatClientException
from agent_framework.openai import OpenAIChatCompletionClient

from .broken_replies import RetryBrokenReplies
from .review_steps import answer_task
from .reviews import Reviews

logger = logging.getLogger(__name__)


class ReviewInSteps(ChatMiddleware):
    """Answers a message with a review in fixed steps, instead of one call to the model."""

    def __init__(self, reviews: Reviews, client: OpenAIChatCompletionClient) -> None:
        self._reviews = reviews
        # Has no tools, and each question is a new chat.
        self._judge = Agent(name="judge", client=client, middleware=[RetryBrokenReplies()])

    async def process(self, context: ChatContext, call_next: Callable[[], Awaitable[None]]) -> None:
        prompt = next((message.text for message in reversed(context.messages) if message.role == "user"), "")

        async def updates() -> AsyncIterator[ChatResponseUpdate]:
            async for text in answer_task(self._reviews, self._ask, prompt):
                yield ChatResponseUpdate(contents=[Content.from_text(text)], role="assistant")

        stream = ResponseStream(updates(), finalizer=ChatResponse.from_updates)
        context.result = stream if context.stream else await stream.get_final_response()

    async def _ask(self, question: str, material: str) -> str:
        answer = ""
        try:
            async for update in self._judge.run(f"{question}\n{material}", stream=True):
                answer += update.text or ""
        except ChatClientException as error:  # one failed call must not end the whole review
            logger.warning("A question of the review failed: %s", error)
            return ""
        return answer


def build_reviewer(reviews: Reviews, client: OpenAIChatCompletionClient) -> Agent:
    return Agent(
        name="reviewer",
        description="Compares a pull request of the mathprep app with its request. Read-only",
        client=client,
        middleware=[ReviewInSteps(reviews, client)],
    )
