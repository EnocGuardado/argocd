# Homelab agents

## Decisions
- Microsoft Agent Framework, not AutoGen: AutoGen is archived and unmaintained.
- The watcher reads Prometheus only, so it needs no Kubernetes permissions.
- Models come from FreeLLMAPI through the Chat Completions API.
- Alerts are not sent anywhere yet; the watcher answers on request.

## Progress
1. Homelab watcher
   - ✅ argocd PR 8: agent code, tests, image build
   - ✅ argocd PR 9: deployed at https://agents.192.168.0.201.sslip.io
   - To ship a code change: merge it, then update the image tag in a second PR
2. Math app (algebra 1 to calculus) in `EnocGuardado/mathprep`, written by the `math-coder` agent in DevUI, not by Claude
   - mathprep PR 2: first unit, by Claude, as the example to follow
   - ✅ argocd PR 10: `math-coder` agent code
   - ✅ mathprep test workflow, added by the user, so that the agent can see test results
   - ✅ argocd PR 11: deployment PR with the new image tag, `GITHUB_TOKEN` and the coder settings
   - 🔄 mathprep PR 3: the agent's first task. The code works, but its new test fails and it wrongly blamed checkout
   - ✅ argocd PR 12: show the agent the failed test instead of GitHub's cleanup log
   - 🔄 argocd: image tag update that deploys PR 12
3. Local LLM (Ollama, Open WebUI RAG, QLoRA with Unsloth)
   - No node advertises a GPU to Kubernetes. Fine-tuning needs one, in the homelab or rented.

## Gotchas
- The Claude token cannot push `.github/workflows`; the user adds workflow files.
- GitHub only runs workflows from `.github/workflows`.
- DevUI needs `DEVUI_AUTH_TOKEN` when it listens beyond localhost, and is a sample app: LAN only.
- A new GHCR package may be private; the cluster then cannot pull it without a pull secret.
- Argo CD metrics are not scraped, so the watcher cannot see Application sync state.
