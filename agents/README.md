# Homelab agents

AI agents built with [Microsoft Agent Framework](https://github.com/microsoft/agent-framework) and served through DevUI. Models come from FreeLLMAPI.

| Agent | What it does | Access |
|---|---|---|
| `homelab-watcher` | Checks nodes, pods, restarts, reboots, disks, memory and alerts, and explains problems | Prometheus queries only |
| `math-coder` | Develops [mathprep](https://github.com/EnocGuardado/mathprep) through draft pull requests | One GitHub repository |
| `reviewer` | Compares a `mathprep` pull request with its request | The same repository, read-only |

`math-coder` can write only to `agent/*` branches, cannot change `.github/`, and cannot merge. It runs no code in the cluster: GitHub Actions runs the tests. Its token should be limited to the one repository, and a branch rule should protect `main`. When the same call fails three times in a row, the tool tells it to stop and report the problem. The same happens when five versions of its code have failed the tests, and it is told when it goes back to a version that failed before.

`reviewer` has its own GitHub token, which can only read, and no tool that writes. Free models lose their way in a long review, so code controls the steps and each model call answers one question:

1. Compare the files with each sentence of the request, and look again at those that seem to be missing.
2. Judge each changed line of a text, and each branch and comment of code. Code checks that no line was left out. Then look for other mistakes in code and tests.
3. Try to disprove each finding. Code drops a finding if its quoted line does not exist or is not part of the change. The report lists the findings that the second call rejected.

The verdict is `CHANGES NEEDED`, `NOTHING FOUND` or, if answers were unusable, `INCOMPLETE`. It is a hint: a person still reviews and merges.

When a model's reply breaks off halfway, `math-coder` and `reviewer` drop it and repeat that one call, at most twice, and log `Reply broke off`. FreeLLMAPI switches models only before a reply starts. The text therefore appears one reply at a time, not word by word.

Each model call of `math-coder` and `reviewer` is logged as one `model_call` line: the provider and model that FreeLLMAPI chose, the models that failed before it, the seconds and the tokens. A `check_tests` line says how long the agent waited for GitHub Actions. Neither contains any text of the chat.

```text
model_call chat=3f2a9c01d4e5b677 result=ok model=groq/openai/gpt-oss-120b seconds=12.3 tokens_in=5200 tokens_out=340
check_tests result=PASSED waited=40s
```

The health checks are fixed queries in `homelab_agents/health.py`. The model explains the results; it does not decide them. A check that cannot run reports `UNKNOWN`, never `OK`.

Metric names, pod names and node names are sent to whichever provider FreeLLMAPI selects. Do not give an agent logs or Secrets without considering that.

## Connector

`homelab_agents/connector.py` is an MCP server that lets Claude give `math-coder` a task and `reviewer` a pull request. It runs as its own Deployment from the same image, and has four tools:

| Tool | What it does |
|---|---|
| `start_task` | Sends a prompt to `math-coder` in a new chat, which you can also open in DevUI |
| `start_review` | Sends a pull request number and the original request to `reviewer`. Can review an earlier commit |
| `check_task` | Shows the state, the last tool calls and the reply |
| `stop_task` | Stops the task or review. Commits already made stay on the branch |

It runs one task or review at a time and cannot reach `homelab-watcher`. It keeps the DevUI token to itself: clients log in with a separate password. Every prompt is written to its log. A restart of the connector stops the running task, and a chat you start in DevUI yourself does not count as its task.

## Configuration

| Variable | Purpose |
|---|---|
| `PROMETHEUS_URL` | Prometheus base URL |
| `OPENAI_BASE_URL` | FreeLLMAPI URL ending in `/v1` |
| `OPENAI_API_KEY` | FreeLLMAPI unified key |
| `OPENAI_CHAT_COMPLETION_MODEL` | Model or routing strategy, for example `auto` |
| `DEVUI_AUTH_TOKEN` | Login token for the web page |
| `GITHUB_TOKEN_FILE` | Optional. File with the GitHub token, read again for every request. Enables `math-coder` |
| `CODER_REPOSITORY` | Repository for `math-coder` and `reviewer`, as `owner/name` |
| `CODER_MODEL` | Model for `math-coder`, for example `auto:smart` |
| `REVIEWER_TOKEN_FILE` | Optional. File with a GitHub token that can only read. Enables `reviewer` |
| `REVIEWER_MODEL` | Model for `reviewer` |

The connector starts with `python -m homelab_agents.connector` and uses:

| Variable | Purpose |
|---|---|
| `DEVUI_URL` | DevUI base URL |
| `DEVUI_AUTH_TOKEN` | Login token for DevUI |
| `CONNECTOR_PASSWORD` | Password for MCP clients, at least 32 characters |
| `CONNECTOR_HOST` | Host name in the URL that clients use; others are refused |

## Development

```bash
cd agents
python3 -m unittest discover -t . -s tests   # standard library only
docker build -t homelab-agents . && ./smoke-test.sh homelab-agents
```

GitHub Actions runs both on pull requests, and publishes `ghcr.io/enocguardado/homelab-agents` from `main`.
