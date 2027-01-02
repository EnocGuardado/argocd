# RKE2 Kubernetes GitOps Homelab

This repository is the source of truth for Kubernetes infrastructure and application configuration managed through Argo CD.

The homelab runs a unified nine-node RKE2 Kubernetes cluster consisting of Proxmox virtual machines and HP EliteDesk bare-metal workers. Infrastructure and applications are managed declaratively using GitOps.

**Repository:** https://github.com/EnocGuardado/argocd

**Primary branch:** `main`

**GitOps root:** `clusters/production`

**Documentation status:** December 27, 2026

---

## 1. Cluster Overview

### Platform

| Component | Configuration |
|---|---|
| Virtualization | Proxmox VE 7.0.14 |
| Proxmox host | `pve` — 192.168.0.34 |
| Kubernetes distribution | RKE2 v1.37.3+rke2r1 |
| Operating system | Ubuntu Server 26.04.1 LTS |
| Control-plane nodes | 3 Proxmox VMs |
| Virtual worker nodes | 3 Proxmox VMs |
| Physical worker nodes | 3 HP EliteDesk systems |
| Total Kubernetes nodes | 9 |
| Container runtime | containerd |
| Pod networking | Canal (Flannel networking, Calico network policy) |
| API virtual IP | 192.168.0.254 |
| Load balancing | MetalLB |
| Ingress | Traefik |
| Certificates | cert-manager |
| GitOps | Argo CD v3.6.7 |
| Secrets management | OpenBao |
| External secrets | External Secrets Operator |
| Persistent storage | Rancher Local Path Provisioner |

### Kubernetes Nodes

All nine nodes were verified as `Ready` on December 27, 2026.

| Node | Role | Address | Platform |
|---|---|---|---|
| `rke2-cp-01` | Control plane, etcd | 192.168.0.169 | Proxmox VM |
| `rke2-cp-02` | Control plane, etcd | 192.168.0.144 | Proxmox VM |
| `rke2-cp-03` | Control plane, etcd | 192.168.0.8 | Proxmox VM |
| `rke2-worker-01` | Worker | 192.168.0.103 | Proxmox VM |
| `rke2-worker-02` | Worker | 192.168.0.33 | Proxmox VM |
| `rke2-worker-03` | Worker | 192.168.0.107 | Proxmox VM |
| `hp-worker-01` | Worker | 192.168.0.89 | HP EliteDesk |
| `hp-worker-02` | Worker | 192.168.0.96 | HP EliteDesk |
| `hp-worker-03` | Worker | 192.168.0.148 | HP EliteDesk |

The three HP systems are physical workers in the same Kubernetes cluster, not a separate staging cluster.

### Networking

| Component | Configuration |
|---|---|
| Kubernetes API VIP | `192.168.0.254` |
| MetalLB address pool | `192.168.0.200-192.168.0.210` |
| Traefik external IP | `192.168.0.201` |
| Pod CIDR | `10.42.0.0/16` |
| CNI | Canal (`rke2-canal`) |
| Internal application DNS | `*.192.168.0.201.sslip.io` |

Application endpoints use sslip.io hostnames rather than requiring a local DNS server.

IPv4 is the preferred network path. IPv6 is not relied upon for cluster access.

---

## 2. GitOps Architecture

Argo CD manages infrastructure and applications through declarative resources in this repository.

The bootstrap Application is located at:

`bootstrap/root-application.yaml`

It references:

- Repository: `https://github.com/EnocGuardado/argocd.git`
- Branch: `main`
- Path: `clusters/production`

The `production-root` Application manages the production Kustomization, which declares the child Applications.

### Deployment workflow

1. Make configuration changes on a branch.
2. Run `./scripts/validate-manifests.sh` and `git diff --check`.
3. Open a pull request against the protected `main` branch and wait for its checks.
4. Review the complete diff.
5. Merge the pull request.
6. Allow Argo CD to detect repository changes.
7. Review Application synchronization and health.
8. Synchronize the affected Applications manually. No Application has automated sync enabled, so merging to `main` does not deploy by itself. The exception is the temporary [mathprep previews](#mathprep-previews).
9. Verify the resulting Kubernetes resources.

Git is the source of truth for declarative configuration. Production changes should be made through GitOps rather than unmanaged live patches.

### Networking and ingress

The cluster uses:

- **kube-vip:** Kubernetes API virtual IP.
- **MetalLB:** External service IP allocation.
- **Traefik:** Ingress routing.
- **cert-manager:** TLS certificate lifecycle management.
- **Canal:** Pod networking through Flannel and network policy enforcement through Calico.

These components are part of the running infrastructure. Their configuration and application integration are maintained through the repository where applicable.

---

## 3. Persistent Storage

The cluster uses Rancher Local Path Provisioner for node-local persistent volumes.

| Setting | Configuration |
|---|---|
| Storage class | `local-path` |
| Default storage class | No |
| Volume type | Node-local filesystem path |
| Reclaim policy | `Retain` |
| Binding mode | `WaitForFirstConsumer` |
| Provisioner directory | `/var/lib/local-path-provisioner` |

The provisioner is configured for the worker nodes.

Local-path storage is not shared or replicated across nodes. A volume remains tied to the node on which it was provisioned.

Operational considerations:

- A workload using a local-path PVC cannot simply move to another node and retain access to the same data.
- Node failure can make associated data unavailable.
- Moving a stateful workload requires an explicit data migration or backup-and-restore procedure.
- PVC and PV deletion must be handled carefully, particularly with `Retain` reclaim policies.

The Proxmox host uses local Btrfs RAID0 storage. RAID0 provides no disk redundancy and must not be treated as a backup.

---

## 4. Secrets Management

### OpenBao

OpenBao provides centralized secrets management using KV v2 and integrated Raft storage.

| Component | Configuration |
|---|---|
| Helm chart | 0.30.8 |
| OpenBao server | 2.7.3 |
| Namespace | `openbao` |
| Active release | `openbao-restore` (pod `openbao-restore-0`) |
| Retired release | `openbao` (scaled to 0 replicas) |
| Deployment | Single-replica integrated Raft |
| Production node | `rke2-worker-01` (pinned by `nodeSelector`) |
| Storage backend | Integrated Raft |
| Persistent volume | 10 GiB |
| Storage class | `local-path` |
| TLS | Enabled |
| UI | Enabled in the server configuration; no dedicated UI Service |
| Injector | Disabled |
| CSI provider | Disabled |
| Seal mechanism | Shamir |

OpenBao uses integrated Raft storage for persistent secrets data.

The single-replica configuration does not provide high availability. A single Raft member has no redundant peer to take over if the node or storage becomes unavailable.

The production OpenBao endpoint is internal to the Kubernetes cluster:

`https://openbao-restore.openbao.svc.cluster.local:8200`

On December 27, 2026, External Secrets Operator was switched to the restored instance and the original `openbao` release was scaled to zero:

| Release | Values file | Replicas | Data PVC | PVC node |
|---|---|---|---|---|
| `openbao-restore` | `infrastructure/openbao/restore-values.yaml` | 1 | `data-openbao-restore-0` | `rke2-worker-01` |
| `openbao` | `infrastructure/openbao/values.yaml` | 0 | `data-openbao-0` | `hp-worker-02` |

Despite its name, `openbao-restore` is the production instance. Do not remove it as a leftover restore test. The retired release's PVC is still present.

The `openbao-ingress` NetworkPolicy selects the server pods of both releases and allows ingress on port 8200 from External Secrets Operator pods. `openbao-from-snapshot` adds the snapshot job; nothing else gets in. The `openbao-restore-isolate` policy has no allow rules, but NetworkPolicies are additive, so it does not block the traffic that `openbao-ingress` allows.

TLS certificates are managed through cert-manager using the OpenBao internal CA.

### Unsealing and recovery

OpenBao uses Shamir seal configuration with five shares and a threshold of three.

Initialization material and unseal shares are stored outside Git. They must remain private and must never be committed, uploaded, or printed.

Operational recovery procedures cover:

- Checking initialization and seal status.
- Unsealing an existing instance.
- Raft snapshot creation.
- Snapshot restoration.
- Recovery verification.
- Backup retention and restore testing.

Never run `bao operator init` against an existing initialized production instance.

A daily job saves a Raft snapshot to `hp-worker-01`, away from the OpenBao PVC, and keeps the newest 30. See [OpenBao snapshots](infrastructure/openbao/snapshots/README.md) for the setup, the restore test and the recovery steps.

### External Secrets Operator

External Secrets Operator integrates Kubernetes workloads with OpenBao.

| Component | Configuration |
|---|---|
| Helm chart | 2.15.0 |
| Namespace | `external-secrets` |
| Service account | `external-secrets` |
| Authentication | Kubernetes authentication |
| SecretStore | `openbao` |
| ClusterSecretStores | `freellmapi-openbao`, `monitoring-openbao` |

ESO obtains short-lived Kubernetes service account tokens through the TokenRequest API.

The OpenBao integration uses dedicated policies and authentication roles.

The FreeLLMAPI integration uses the `freellmapi-read` policy.

TLS verification is enabled using the OpenBao CA certificate, read from the `openbao-ca` ConfigMap in the `external-secrets` namespace. It is defined in `infrastructure/external-secrets/openbao-ca.yaml` and must be updated if the OpenBao root CA is reissued, for example when rebuilding the cluster.

No static OpenBao root token is stored in Kubernetes for normal ESO authentication.

### ExternalSecret workloads

| ExternalSecret | Namespace | Store | Purpose |
|---|---|---|---|
| `freellmapi-config` | `freellmapi` | `freellmapi-openbao` | Application configuration and encryption key |
| `grafana-admin` | `monitoring` | `monitoring-openbao` | Grafana administrator credentials |
| `homelab-agents` | `homelab-agents` | `freellmapi-openbao` | FreeLLMAPI key and web login token |
| `math-coder-github-app` | `homelab-agents` | `freellmapi-openbao` | Private key of the `math-coder` GitHub App |
| `math-coder-github-token` | `homelab-agents` | `GithubAccessToken` generator | GitHub token, limited to `mathprep` and renewed every 30 minutes |
| `reviewer-github-token` | `homelab-agents` | `GithubAccessToken` generator | The same for `reviewer`, but read-only |
| `eso-demo` | `external-secrets` | `openbao` | Integration verification |

The FreeLLMAPI integration uses:

- ClusterSecretStore: `freellmapi-openbao`
- ExternalSecret: `freellmapi-config`
- OpenBao KV path: `freellmapi/config`

The ExternalSecret delivers the application configuration and encryption key into the FreeLLMAPI namespace.

The ESO demonstration integration has also been used to verify authentication, TLS communication, secret retrieval, and Kubernetes Secret synchronization.

Never print or commit actual secret values.

---

## 5. Monitoring and Observability

The monitoring stack is deployed through Argo CD.

| Component | Configuration |
|---|---|
| Helm chart | kube-prometheus-stack 96.9.1 |
| Namespace | `monitoring` |
| Metrics collection | Prometheus |
| Dashboards | Grafana |
| Alerting | Alertmanager |
| Node metrics | Node Exporter |
| Kubernetes metrics | kube-state-metrics |

The monitoring stack includes Prometheus, Grafana, Alertmanager, the Prometheus Operator, kube-state-metrics, and Node Exporter.

Node Exporter provides infrastructure metrics across the Kubernetes nodes.

Monitoring covers Kubernetes infrastructure metrics, node health, storage utilization, and application availability.

etcd alerts for lost members, missing or changing leaders, and slow disk writes are defined in `infrastructure/monitoring/homelab-etcd-alerts.yaml`.

### Access

| Service | URL |
|---|---|
| Grafana | https://grafana.192.168.0.201.sslip.io |
| Argo CD | https://argocd.192.168.0.201.sslip.io |
| Rancher | https://rancher.192.168.0.201.sslip.io |

The read-only Claude agent (`claude-agent/claude-readonly`) can query Prometheus through the Kubernetes API server proxy. Access is limited to GET requests to the Prometheus Service by `infrastructure/monitoring/claude-prometheus-reader-rbac.yaml`.

Additional monitoring work includes dashboard refinement, actionable alerts, storage-pressure monitoring, and recovery validation.

### Logs and traces

The `telemetry` Application adds logs and traces to Grafana, under **Explore**.

| Component | Purpose |
|---|---|
| OpenTelemetry collector | Runs on the six workers, reads pod logs and receives traces |
| Loki | Stores logs for seven days |
| Tempo | Stores traces for seven days |

- Example log search: `{service_name="homelab-agents"} |= "error"`. The service name is the container name.
- A new trace takes about 30 seconds to appear in search.
- Applications send traces to `http://collector.telemetry.svc.cluster.local:4318/v1/traces`. The collector's network policy lists the namespaces that may do so.
- Loki and Tempo have no login. A network policy lets only Grafana read them.
- Logs can contain anything an application prints. Never log secrets.
- Control-plane pods are not collected, because those nodes have little free memory and disk.
- Loki and Tempo store their data on `hp-worker-01`, without a backup.

---

## 6. AI Platform

The homelab hosts an AI application stack built around FreeLLMAPI and AI Counsel.

### FreeLLMAPI

FreeLLMAPI provides a unified inference API and provider management interface.

| Component | Configuration |
|---|---|
| Namespace | `freellmapi` |
| Service port | 3001 |
| Persistent storage | 5 GiB local-path PVC |
| Container image | `ghcr.io/tashfeenahmed/freellmapi`, pinned by digest |
| External endpoint | https://freellmapi.192.168.0.201.sslip.io |

The provider dashboard has reported eight healthy providers:

- Google AI Studio
- Groq
- NVIDIA NIM
- Mistral
- OpenRouter
- Cohere
- Cloudflare Workers AI
- Zhipu AI

FreeLLMAPI provides model discovery, provider routing, and inference access for AI workloads.

Provider availability, rate limits, cooldowns, and inference timeouts are operational constraints, particularly for free-tier model endpoints.

Provider credentials are stored in OpenBao and delivered through ESO.

### AI Counsel

AI Counsel provides multi-model deliberation using FreeLLMAPI as its inference backend.

| Component | Configuration |
|---|---|
| Namespace | `llm-council` |
| Container image | `ghcr.io/jacob-bd/the-ai-counsel`, pinned by digest |
| Service port | 8001 |
| External endpoint | https://council.192.168.0.201.sslip.io |
| Health endpoint | `/api/health` |

The configured model lineup is:

| Role | Provider | Model |
|---|---|---|
| Chairman | Groq | `gpt-oss-120b` |
| Member | Cloudflare Workers AI | `llama-3.3-70b-fp8-fast` |
| Member | Cohere | `command-r7b` |
| Member | OpenRouter | `nemotron-3-nano-30b-reasoning` |

The application supports:

- Chat Only
- Chat + Ranking
- Full Deliberation

The lineup deliberately uses different providers to reduce dependence on a single provider during deliberation.

Health endpoint:

`https://council.192.168.0.201.sslip.io/api/health`

### Homelab Agents

AI agents built with Microsoft Agent Framework. `homelab-watcher` checks cluster health on request. `math-coder` develops [mathprep](https://github.com/EnocGuardado/mathprep) through draft pull requests, and `reviewer` checks them without write access. See [agents/README.md](agents/README.md).

| Component | Configuration |
|---|---|
| Namespace | `homelab-agents` |
| Container image | `ghcr.io/enocguardado/homelab-agents`, tagged with the commit that built it |
| Service port | 8080 |
| External endpoint | https://agents.192.168.0.201.sslip.io |
| Login | `devui_token` from OpenBao path `freellmapi/homelab-agents` |
| Cluster access | Prometheus queries only |
| GitHub access | The agent's own GitHub App, installed only on `mathprep`. Private key: `private_key` at OpenBao KV path `freellmapi/math-coder-github-app`. External Secrets turns it into a token that is valid for one hour |

Conversations are held in memory and are lost when the pod restarts.

### Mathprep

A personal math tutor, developed in [its own repository](https://github.com/EnocGuardado/mathprep). To release a change, set the image tag to the `mathprep` commit that built it.

| Component | Configuration |
|---|---|
| Namespace | `mathprep` |
| Container image | `ghcr.io/enocguardado/mathprep`, tagged with the commit that built it |
| Service port | 8080 |
| External endpoint | https://math.192.168.0.201.sslip.io |
| Login | None; home network only |

Progress is a SQLite file on the `mathprep-data` volume (`local-path`): it survives restarts, lives on one node and has no backup. The current practice problem is held in memory and is lost when the pod restarts.

### Mathprep previews

Each open pull request in the `mathprep` repository runs as a temporary copy at `https://math-pr<number>.192.168.0.201.sslip.io`. This replaces a staging cluster. An ApplicationSet checks GitHub every three minutes, deploys the newest commit and deletes the copy when the pull request closes.

Previews run code that nobody has reviewed, so:

- Only pull requests by the owner's two GitHub accounts and by the `math-coder` GitHub App are deployed.
- A network policy lets a preview answer Traefik and nothing else.
- They hold no secrets, use a separate image package (`ghcr.io/enocguardado/mathprep-preview`) and start with an empty progress database.
- A quota limits all previews together to 2 GiB of memory and 4 CPUs.

The manifests are in this repository, so a pull request can change the application but not how it is deployed.

---

## 7. Repository Structure

The repository is organized into bootstrap configuration, production Application definitions, infrastructure configuration, and application manifests.

```text
.
├── README.md
├── bootstrap/
│   └── root-application.yaml
├── clusters/
│   └── production/
│       ├── kustomization.yaml
│       ├── applications-project.yaml
│       ├── local-path-provisioner.yaml
│       ├── openbao-certificates.yaml
│       ├── openbao.yaml
│       ├── openbao-restore.yaml
│       ├── openbao-restore-network-policy.yaml
│       ├── openbao-snapshots.yaml
│       ├── external-secrets.yaml
│       ├── external-secrets-token-rbac.yaml
│       ├── openbao-secret-store.yaml
│       ├── argocd-network-policies.yaml
│       ├── security-network-policies.yaml
│       ├── monitoring.yaml
│       ├── telemetry.yaml
│       ├── freellmapi.yaml
│       ├── llm-council.yaml
│       ├── homelab-agents.yaml
│       ├── mathprep.yaml
│       └── mathprep-previews.yaml
├── infrastructure/
│   ├── argocd/network-policies/
│   ├── external-secrets/
│   ├── monitoring/
│   ├── telemetry/
│   ├── security/network-policies/
│   └── openbao/
│       ├── freellmapi-policy.hcl
│       ├── values.yaml
│       ├── restore-values.yaml
│       ├── snapshot-policy.hcl
│       ├── certificates/
│       └── snapshots/
├── agents/
│   ├── homelab_agents/
│   └── tests/
├── scripts/
│   └── validate-manifests.sh
└── applications/
    ├── freellmapi/
    ├── homelab-agents/
    ├── llm-council/
    ├── mathprep/
    └── mathprep-previews/
```

The structure above highlights the primary GitOps entry points. Consult the repository itself for the complete current file inventory.

---

## 8. Argo CD Applications

The production root Kustomization declares the following child Applications:

| Application | Purpose |
|---|---|
| `argocd-network-policies` | Argo CD network policy and resource exclusion configuration |
| `security-network-policies` | OpenBao ingress network policy |
| `local-path-provisioner` | Node-local persistent storage |
| `openbao-certificates` | OpenBao TLS certificates |
| `openbao` | Retired OpenBao release, scaled to zero |
| `openbao-restore` | Active OpenBao release |
| `openbao-snapshots` | Daily OpenBao snapshots |
| `external-secrets` | External Secrets Operator |
| `openbao-secret-store` | OpenBao/ESO integration |
| `monitoring` | Prometheus and Grafana stack |
| `telemetry` | Logs and traces: OpenTelemetry collector, Loki and Tempo |
| `freellmapi` | Inference API and provider management |
| `llm-council` | Multi-model deliberation application |
| `homelab-agents` | AI agents and their web page |
| `mathprep` | Personal math tutor |
| `mathprep-previews` | Temporary copies of `mathprep` for open pull requests |

Together with `production-root`, this represents seventeen Argo CD Applications, plus one per open `mathprep` pull request.

`freellmapi`, `homelab-agents`, `llm-council` and `mathprep` belong to the Argo CD project `applications`. It limits them to this repository, their own namespaces and the kinds of resources that they use. To deploy a new kind of resource, add it to `clusters/production/applications-project.yaml` first. The previews have their own project, and the platform components still use `default`.

Application health should be checked directly rather than assumed from repository configuration.

---

## 9. GitOps Workflow and Verification

All infrastructure and application changes should follow the GitOps workflow.

### Useful Git commands

```bash
git status --short --branch
git diff
git diff --check
git diff --cached --check
git log -1 --oneline
```

### Validate manifests

```bash
./scripts/validate-manifests.sh
```

The script builds every Kustomization and the preview chart, then checks each resource against the schemas of the cluster's Kubernetes version and of the installed CRDs. It needs `kustomize`, `helm` and [`kubeconform`](https://github.com/yannh/kubeconform). The `manifests` workflow runs it on every pull request. It does not render the third-party Helm charts.

After a cluster upgrade, update `KUBERNETES_VERSION` in the script.

### Verify cluster nodes

```bash
kubectl get nodes -o wide
```

### Verify Argo CD

```bash
kubectl get applications -n argocd
```

### Verify workloads

```bash
kubectl get pods -A
```

### Verify OpenBao and ESO

```bash
kubectl get pods -n openbao -o wide
kubectl get pvc -n openbao
kubectl get secretstore -n external-secrets
kubectl get clustersecretstore
kubectl get externalsecrets -A
```

Routine verification must not retrieve or print Kubernetes Secret values, OpenBao tokens, initialization material, or unseal shares.

---

## 10. Security Guidelines

- Never commit plaintext credentials, tokens, unseal shares, or private keys.
- Keep OpenBao initialization material outside Git.
- Never expose root tokens or unseal shares in terminal output.
- Prefer short-lived authentication tokens over static credentials.
- Keep TLS verification enabled for internal service communication.
- Use dedicated OpenBao policies and authentication roles.
- Apply least-privilege RBAC to service accounts.
- Use default-deny NetworkPolicies where appropriate.
- Review Git changes before synchronization.
- Protect the `main` branch and require human review for production changes.
- Store application credentials in OpenBao and distribute them through ESO.
- Preserve node-local persistent data until backups and recovery have been verified.

---

## 11. Operational Logging

Log storage is bounded to prevent uncontrolled growth.

### Proxmox

The Proxmox systemd journal is configured with:

| Setting | Value |
|---|---|
| Persistent journal maximum | 500 MiB |
| Minimum free filesystem space | 5 GiB |
| Journal retention | 30 days |
| Runtime journal maximum | 100 MiB |

Configuration:

`/etc/systemd/journald.conf.d/limits.conf`

### Kubernetes

The kubelet container log configuration uses:

| Setting | Value |
|---|---|
| Maximum container log size | 10 MiB |
| Maximum rotated files | 5 |

These settings bound container log growth through rotation.

---

## 12. Project Roadmap

The project is intended to provide a zero-cost or near-zero-cost, open-source platform for AI applications, agents, and SRE experimentation.

### Phase 1 — GitOps and Infrastructure

- Maintain the production root Application.
- Keep infrastructure and application configuration declarative.
- Validate all changes before committing.
- Maintain accurate documentation.
- Continue reviewing network policies and service-account permissions.

### Phase 2 — OpenBao Recovery and Resilience

- Maintain reliable OpenBao operation on `rke2-worker-01`.
- Test the restoration of a Raft snapshot every three months.
- Copy the snapshots to a place outside the house.
- Verify Shamir unsealing procedures.
- Verify ESO SecretStore and ExternalSecret synchronization.
- Evaluate a future multi-replica OpenBao deployment.

### Phase 3 — Monitoring and SRE

- Refine Grafana dashboards for all nine nodes.
- Build a unified infrastructure overview.
- Add actionable node, disk, storage, and workload alerts.
- Monitor OpenBao, ESO, and application health.
- Validate alert delivery and recovery procedures.
- Continue controlling log growth and resource consumption.

### Phase 4 — AI Platform

- Maintain FreeLLMAPI provider health.
- Improve provider failover and cooldown handling.
- Monitor inference latency and failures.
- Maintain OpenBao-backed provider credentials.
- Improve AI Counsel deliberation reliability.
- Evaluate additional AI workloads within available host resources.

### Phase 5 — Automation and Agents

- Run agents with Microsoft Agent Framework; see [agents/README.md](agents/README.md).
- Explore MCP workflows.
- Integrate GitHub and filesystem tools.
- Implement GitHub Actions security gates.
- Extend the manifest validation to the third-party Helm charts.
- Require human approval before production deployment.
- Integrate security scanning and automated checks.

---

## 13. Project Principles

The project follows these principles:

- Open-source software wherever practical.
- Zero-cost or near-zero-cost operation.
- Declarative infrastructure management.
- Git as the source of truth.
- Argo CD for continuous reconciliation.
- Helm for upstream applications where appropriate.
- Kustomize for custom Kubernetes resources.
- OpenBao for centralized secrets management.
- ESO for Kubernetes secret delivery.
- Least-privilege security.
- Human approval for production changes.
- Explicit backup and recovery procedures for stateful workloads.
- No unnecessary separate staging cluster for this homelab.

---

**Repository:** https://github.com/EnocGuardado/argocd

**Primary branch:** `main`

**GitOps root:** `clusters/production`
