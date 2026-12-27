# Homelab agents

## Decisions
- Microsoft Agent Framework, not AutoGen: AutoGen is archived and unmaintained.
- The watcher reads Prometheus only, so it needs no Kubernetes permissions.
- Models come from FreeLLMAPI through the Chat Completions API.
- Alerts are not sent anywhere yet; the watcher answers on request.

## Progress
1. Homelab watcher
   - 🔄 PR A: agent code, tests, image build
   - PR B: Kubernetes manifests, using the image digest PR A publishes after merge
2. Math app (algebra 1 to calculus), in its own repository, with coding agents helping
3. Local LLM (Ollama, Open WebUI RAG, QLoRA with Unsloth)
   - No node advertises a GPU to Kubernetes. Fine-tuning needs one, in the homelab or rented.

## Gotchas
- The Claude token cannot push `.github/workflows`; the user adds workflow files.
- GitHub only runs workflows from `.github/workflows`.
- DevUI needs `DEVUI_AUTH_TOKEN` when it listens beyond localhost, and is a sample app: LAN only.
- A new GHCR package may be private; the cluster then cannot pull it without a pull secret.
- Argo CD metrics are not scraped, so the watcher cannot see Application sync state.
