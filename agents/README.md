# Homelab agents

AI agents built with [Microsoft Agent Framework](https://github.com/microsoft/agent-framework) and served through DevUI. Models come from FreeLLMAPI.

| Agent | What it does | Access |
|---|---|---|
| `homelab-watcher` | Checks nodes, pods, restarts, reboots, disks, memory and alerts, and explains problems | Prometheus queries only |
| `math-coder` | Develops [mathprep](https://github.com/EnocGuardado/mathprep) through draft pull requests | One GitHub repository |

`math-coder` can write only to `agent/*` branches, cannot change `.github/`, and cannot merge. It runs no code in the cluster: GitHub Actions runs the tests. Its token should be limited to the one repository, and a branch rule should protect `main`. When the same call fails three times in a row, the tool tells it to stop and report the problem.

When a model's reply breaks off halfway, `math-coder` drops it and repeats that one call, at most twice, and logs `Reply broke off`. FreeLLMAPI switches models only before a reply starts. The text therefore appears one reply at a time, not word by word.

The health checks are fixed queries in `homelab_agents/health.py`. The model explains the results; it does not decide them. A check that cannot run reports `UNKNOWN`, never `OK`.

Metric names, pod names and node names are sent to whichever provider FreeLLMAPI selects. Do not give an agent logs or Secrets without considering that.

## Configuration

| Variable | Purpose |
|---|---|
| `PROMETHEUS_URL` | Prometheus base URL |
| `OPENAI_BASE_URL` | FreeLLMAPI URL ending in `/v1` |
| `OPENAI_API_KEY` | FreeLLMAPI unified key |
| `OPENAI_CHAT_COMPLETION_MODEL` | Model or routing strategy, for example `auto` |
| `DEVUI_AUTH_TOKEN` | Login token for the web page |
| `GITHUB_TOKEN` | Optional. Enables `math-coder` |
| `CODER_REPOSITORY` | Repository for `math-coder`, as `owner/name` |
| `CODER_MODEL` | Model for `math-coder`, for example `auto:smart` |

## Development

```bash
cd agents
python3 -m unittest discover -t . -s tests   # standard library only
docker build -t homelab-agents . && ./smoke-test.sh homelab-agents
```

GitHub Actions runs both on pull requests, and publishes `ghcr.io/enocguardado/homelab-agents` from `main`.
