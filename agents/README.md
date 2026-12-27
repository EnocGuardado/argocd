# Homelab agents

AI agents built with [Microsoft Agent Framework](https://github.com/microsoft/agent-framework) and served through DevUI. Models come from FreeLLMAPI.

| Agent | What it does | Access |
|---|---|---|
| `homelab-watcher` | Checks nodes, pods, restarts, reboots, disks, memory and alerts, and explains problems | Prometheus queries only |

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

## Development

```bash
cd agents
python3 -m unittest discover -t . -s tests   # standard library only
docker build -t homelab-agents . && ./smoke-test.sh homelab-agents
```

GitHub Actions runs both on pull requests, and publishes `ghcr.io/enocguardado/homelab-agents` from `main`.
