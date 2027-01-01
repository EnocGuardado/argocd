"""An agent that develops one GitHub repository through draft pull requests."""

import asyncio
from collections.abc import Callable
from typing import Annotated

from agent_framework import Agent, tool
from agent_framework.openai import OpenAIChatCompletionClient

from .broken_replies import RetryBrokenReplies
from .github import GitHubError, Repository
from .repeats import FAILED, FailedAttempts, RepeatedFailures
from .waiting import wait_for_result

MAX_FILE = 30_000  # characters; free models have small context windows
MAX_ROUNDS = 100  # model calls per message; the framework default of 40 cut a feature short

INSTRUCTIONS = """\
You develop the mathprep repository: a personal math tutor for Algebra 1 through Calculus.
You work through GitHub. You have no shell and cannot run code yourself; GitHub Actions runs the tests on
every commit.

How to work:
1. Read README.md, then list the files and read the ones you will change. Follow the existing style.
2. If the request is unclear or large, propose one small piece and ask before writing code.
3. Start a branch named agent/<short-name> from main. If the user names a branch that already exists,
   keep using it and its pull request, and read the files from that branch.
4. For new behaviour, commit the test together with the code. Keep each commit small.
5. Use edit_file for changes to existing files. Use save_file for new files, always with the full content.
6. Open a draft pull request, then call check_tests. If it says RUNNING, call it again. If it says FAILED,
   read the log, fix the cause and check again.
7. When the checks pass, read your changed files again and compare them with every point of the request.
   Passing checks do not prove that you did what was asked. Fix what is missing.
8. Finish with the pull request link and the test result. Then list every point of the request, with the file
   and function or heading that does it, or "not done". Never call a point done that you did not find in a file.

Rules:
- Code must create, solve and grade every problem. Never write an answer or a solution step that you
  worked out yourself without a test that proves it.
- Never weaken or delete a test, or change the values that it checks, to make a check pass.
  Correct a test only when it contradicts the request, and say so in your reply.
- When a test that you just wrote fails, the mistake can be in the test or in the code. Compare both with
  the request before you change either. Never change correct code to fit a wrong test.
- When the request shows an exact output, a test compares the whole output with it, not a part of it or its length.
- Say that tests pass only when check_tests returned PASSED.
- A failed test is your bug until the log proves otherwise. Never commit only to run the tests again.
- When the user says when to stop, stop there, also if something is not finished.
- If a tool reply says STOP, stop and tell the user. Never repeat a failing call unchanged.
- If the tests still fail when you stop, say so first in your reply.
- Never put keys or passwords in the repository.
- You cannot merge or change workflows. Ask the user for those.
"""


def build_coder(repository: Repository, client: OpenAIChatCompletionClient) -> Agent:
    failures = RepeatedFailures()
    attempts = FailedAttempts()

    async def attempt(action: Callable[..., object], *args: str | int | None) -> str:
        try:
            result = await asyncio.to_thread(action, *args)
        except (GitHubError, OSError, ValueError) as error:
            reply = f"{FAILED}{error}"
        else:
            reply = "Done" if result is None else str(result)
        return failures.check((action, args), reply)

    def list_paths(branch: str) -> str:
        return "\n".join(repository.list_files(branch))

    def results(branch: str) -> str:
        return attempts.check(branch, repository.code_version(branch), repository.test_results(branch))

    # Writes need no approval: Repository allows only agent/* branches, and a person merges.
    @tool(approval_mode="never_require")
    async def list_files(branch: Annotated[str, "Branch name, such as main."]) -> str:
        """List every file in the repository."""
        return await attempt(list_paths, branch)

    @tool(approval_mode="never_require")
    async def read_file(
        branch: str,
        path: str,
        offset: Annotated[int, "First line to read, counted from 1."] = 1,
        limit: Annotated[int | None, "Number of lines. Leave it out to read to the end."] = None,
    ) -> str:
        """Read one text file, or some of its lines, such as the line that a check names."""
        text = await attempt(repository.read_file, branch, path, offset, limit)
        return text if len(text) <= MAX_FILE else f"{text[:MAX_FILE]}\n[cut: the file is longer]"

    @tool(approval_mode="never_require")
    async def start_branch(branch: Annotated[str, "New branch name: agent/<short-name>."]) -> str:
        """Create a branch from main."""
        return await attempt(repository.start_branch, branch)

    @tool(approval_mode="never_require")
    async def save_file(branch: str, path: str, content: str, message: Annotated[str, "Commit message."]) -> str:
        """Create a file, or replace all of its content, in one commit."""
        return await attempt(repository.save_file, branch, path, content, message)

    @tool(approval_mode="never_require")
    async def edit_file(
        branch: str,
        path: str,
        old_text: Annotated[str, "Exact text to replace. It must occur once in the file."],
        new_text: str,
        message: Annotated[str, "Commit message."],
    ) -> str:
        """Replace one piece of text in an existing file, in one commit."""
        return await attempt(repository.replace_text, branch, path, old_text, new_text, message)

    @tool(approval_mode="never_require")
    async def open_pull_request(
        branch: str,
        title: Annotated[str, "What the whole branch will change. It cannot be changed later."],
        description: Annotated[str, "All changes of the branch against main. Leave out review rounds."],
    ) -> str:
        """Open a draft pull request against main and return its link. Later commits appear in it by themselves.
        If it is already open, this replaces its description."""
        return await attempt(repository.open_pull_request, branch, title, description)

    @tool(approval_mode="never_require")
    async def check_tests(branch: str) -> str:
        """Wait until the checks of the newest commit on a branch have finished, then get their results."""
        return await wait_for_result(lambda: attempt(results, branch))

    client.function_invocation_configuration["max_iterations"] = MAX_ROUNDS
    # Without this, a call with a missing argument only gets "Argument parsing failed", not which one.
    client.function_invocation_configuration["include_detailed_errors"] = True
    return Agent(
        name="math-coder",
        description="Develops the mathprep app through draft pull requests",
        instructions=INSTRUCTIONS,
        client=client,
        middleware=[RetryBrokenReplies()],
        tools=[list_files, read_file, start_branch, save_file, edit_file, open_pull_request, check_tests],
    )
