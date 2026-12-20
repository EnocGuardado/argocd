# RKE2 Kubernetes GitOps

This repository is the source of truth for Kubernetes infrastructure and application configuration managed through Argo CD.

The cluster runs RKE2 on a combination of Proxmox virtual machines and HP EliteDesk bare-metal systems. Infrastructure and workloads are managed declaratively using GitOps.

**Repository:** https://github.com/EnocGuardado/argocd
**Primary branch:** `main`
**GitOps root:** `clusters/production`

---

## 1. Cluster Overview

### Hardware and Kubernetes

| Component | Configuration |
|---|---|
| Virtualization | Proxmox VE |
| Kubernetes distribution | RKE2 v1.37.3+rke2r1 |
| Operating system | Ubuntu 26.04.1 LTS |
| Control plane | 3 Proxmox VMs |
| Virtual workers | 3 Proxmox VMs |
| Bare-metal workers | 3 HP EliteDesk systems |
| Total Kubernetes nodes | 9 |
| GitOps | Argo CD v3.6.7 |
| Container runtime | containerd |
| Pod networking | RKE2 Canal |
| API virtual IP | kube-vip |
| Load balancing | MetalLB |
| Ingress | Traefik |
| Certificates | cert-manager |
| Persistent storage | Rancher Local Path Provisioner |
| Secrets management | OpenBao |
| External secrets | External Secrets Operator |

### Node Architecture

The cluster consists of:

- Three control-plane nodes running as Proxmox VMs.
- Three worker nodes running as Proxmox VMs.
- Three additional worker nodes running on HP EliteDesk bare-metal systems.

The HP systems are integrated into the same Kubernetes cluster. They do not operate as a separate staging environment.

---

## 2. Architecture

### GitOps

Argo CD manages Kubernetes resources using declarative manifests stored in this repository.

The bootstrap Application is located at:

`bootstrap/root-application.yaml`

It references:

- Repository: `https://github.com/EnocGuardado/argocd.git`
- Branch: `main`
- Path: `clusters/production`

The `production-root` Application references the production Kustomization, which declares the child Applications.

The general deployment workflow is:

1. Make configuration changes locally.
2. Review and validate the changes.
3. Commit and push changes to GitHub.
4. Allow Argo CD to detect repository changes.
5. Review Application synchronization and health.
6. Synchronize Applications when deployment ordering requires it.

Git is the source of truth for the declarative configuration.

### Networking and Ingress

The cluster uses the following networking components:

- **kube-vip:** Provides the Kubernetes API virtual IP.
- **MetalLB:** Provides external IP addresses for Kubernetes services.
- **Traefik:** Handles ingress routing.
- **cert-manager:** Manages TLS certificates.
- **Canal:** Provides pod networking through Flannel and Calico.

These components are part of the cluster's existing infrastructure. Their GitOps integration is not yet complete in the production root Application.

### Persistent Storage

The cluster uses Rancher Local Path Provisioner.

Current configuration:

| Setting | Value |
|---|---|
| Release version | v0.0.39 |
| Storage class | `local-path` |
| Default storage class | No |
| Volume type | `hostPath` |
| Reclaim policy | `Retain` |
| Binding mode | `WaitForFirstConsumer` |
| Provisioner directory | `/var/lib/local-path-provisioner` |

The provisioner configuration explicitly maps storage paths to the six worker nodes:

- `rke2-worker-01`
- `rke2-worker-02`
- `rke2-worker-03`
- `hp-worker-01`
- `hp-worker-02`
- `hp-worker-03`

The default mapping for non-listed nodes has an empty path list.

Local-path volumes reside on individual nodes. They do not provide shared or replicated storage. Workloads using these volumes must account for node-local data placement and recovery.

---

## 3. Secrets Management

### OpenBao

OpenBao provides centralized secrets management using its KV v2 secrets engine and integrated Raft storage.

Current deployment configuration:

| Component | Configuration |
|---|---|
| OpenBao version | 2.7.3 |
| Helm chart | 0.30.8 |
| Storage backend | Integrated Raft |
| Replicas | 1 |
| Persistent volume | 10 GiB |
| Storage class | `local-path` |
| TLS | Enabled |
| UI | Enabled |
| Injector | Disabled |
| CSI provider | Disabled |

**Important:** OpenBao currently runs as a single replica. Although the Helm configuration enables HA mode, a single replica does not provide high availability.

Raft provides integrated storage, but it does not replace a separate backup and recovery strategy.

Production-readiness work remains necessary, including:

- A repeatable unseal procedure.
- Initialization and recovery documentation.
- Raft snapshot backups.
- Recovery testing.
- Application-specific policies and authentication roles.

### External Secrets Operator

External Secrets Operator (ESO) integrates Kubernetes workloads with OpenBao.

Current deployment configuration:

| Component | Configuration |
|---|---|
| Helm chart | 2.15.0 |
| Namespace | `external-secrets` |
| Service account | `external-secrets` |
| CRDs | Installed through Helm |
| OpenBao authentication | Kubernetes authentication |
| SecretStore | `openbao` |

The integration uses:

- Kubernetes authentication between ESO and OpenBao.
- A dedicated OpenBao authentication role.
- The `eso-read` policy for read-only access to `secret/data/*` and `secret/metadata/*`.
- A ConfigMap containing the OpenBao CA certificate for TLS verification.
- A namespaced SecretStore named `openbao`.
- Short-lived Kubernetes service account tokens obtained through token requests.

No static OpenBao root token is stored in Kubernetes for this integration.

The SecretStore is managed through its own Argo CD Application and synchronized after ESO and its CRDs are available.

### ESO Integration Test

A demonstration ExternalSecret is maintained at:

`infrastructure/external-secrets/eso-demo.yaml`

The integration test verifies that:

1. ESO can authenticate to OpenBao.
2. The SecretStore can communicate with OpenBao over TLS.
3. ESO can retrieve an authorized secret.
4. ESO can synchronize the value into a Kubernetes Secret.

The integration test has been verified successfully. The SecretStore reports `Valid` and `Ready`, and the demonstration ExternalSecret reports `SecretSynced` and `Ready`.

The demonstration secret should be removed when the integration test is no longer required.

Never display or commit actual secret values.

---

## 4. Repository Structure

Current tracked repository structure:

```text
.
├── README.md
├── bootstrap/
│   └── root-application.yaml
├── clusters/
│   └── production/
│       ├── .gitkeep
│       ├── kustomization.yaml
│       ├── nginx.yaml
│       ├── local-path-provisioner.yaml
│       ├── openbao-certificates.yaml
│       ├── openbao.yaml
│       ├── external-secrets.yaml
│       ├── external-secrets-token-rbac.yaml
│       └── openbao-secret-store.yaml
├── infrastructure/
│   ├── cert-manager/
│   │   └── .gitkeep
│   ├── metallb/
│   │   └── .gitkeep
│   ├── traefik/
│   │   └── .gitkeep
│   ├── openbao/
│   │   ├── .gitkeep
│   │   ├── values.yaml
│   │   └── certificates/
│   │       ├── certificates.yaml
│   │       └── kustomization.yaml
│   └── external-secrets/
│       ├── .gitkeep
│       ├── kustomization.yaml
│       ├── secret-store.yaml
│       ├── eso-demo.yaml
│       └── values.yaml
└── applications/
    ├── monitoring/
    │   └── .gitkeep
    └── nginx/
        ├── .gitkeep
        ├── deployment.yaml
        ├── service.yaml
        └── kustomization.yaml
```

The cert-manager, MetalLB, and Traefik directories are reserved for future GitOps integration.

The monitoring directory is reserved for the observability phase.

---

## 5. Current Argo CD Applications

The production root Kustomization declares six child Applications:

| Application | Purpose |
|---|---|
| `nginx` | Demonstration workload |
| `local-path-provisioner` | Persistent storage |
| `openbao-certificates` | OpenBao TLS certificates |
| `openbao` | Secrets management |
| `external-secrets` | External Secrets Operator |
| `openbao-secret-store` | OpenBao integration and test |

Together with `production-root`, there are currently seven Argo CD Applications.

### Verified State

The following state has been verified:

- All seven Applications are `Synced` and `Healthy`.
- The OpenBao SecretStore reports `Valid` and `Ready`.
- The ESO integration test reports `SecretSynced` and `Ready`.

---

## 6. GitOps Workflow

All infrastructure and application changes should follow this workflow:

1. Make configuration changes locally.
2. Review the affected files.
3. Validate manifests and Kustomize builds where applicable.
4. Run `git diff --check`.
5. Review the complete Git diff.
6. Commit changes with descriptive messages.
7. Push changes to GitHub.
8. Allow Argo CD to detect repository changes.
9. Review Application synchronization and health.
10. Manually synchronize Applications when deployment ordering requires it.

### Useful Git Commands

```bash
git status --short --branch
git diff
git diff --check
git log -1 --oneline
```

### Kubernetes Verification

```bash
kubectl get nodes -o wide
kubectl get applications -n argocd
kubectl get pods -A
```

### OpenBao and ESO Verification

```bash
kubectl get secretstore -n external-secrets
kubectl get externalsecrets -A
```

Do not retrieve or print Kubernetes Secret data during routine verification.

---

## 7. Security Guidelines

- Never commit plaintext credentials, tokens, unseal shares, or private keys.
- Never expose OpenBao initialization files or root tokens in terminal output.
- Prefer short-lived authentication tokens over static credentials.
- Keep TLS verification enabled for internal service communication.
- Review Git changes before synchronization.
- Protect the `main` branch and require human review before production changes.
- Use default-deny NetworkPolicies where appropriate.
- Avoid granting unnecessary permissions to service accounts.
- Store application credentials in OpenBao and distribute them through ESO.
- Use least-privilege policies and dedicated authentication roles.

---

## 8. Operational Logging

Log storage is bounded to prevent uncontrolled log growth.

### Proxmox

The Proxmox systemd journal is configured with:

| Setting | Value |
|---|---|
| Persistent journal maximum | 500 MiB |
| Minimum free filesystem space | 5 GiB |
| Journal retention | 30 days |
| Runtime journal maximum | 100 MiB |

Configuration file:

`/etc/systemd/journald.conf.d/limits.conf`

### Kubernetes

All nine kubelets currently report:

| Setting | Value |
|---|---|
| Container log maximum size | 10 MiB |
| Container log maximum files | 5 |

These settings provide bounded container log rotation without requiring custom kubelet configuration.

---

## 9. Project Roadmap

The project is intended to provide a zero-cost or near-zero-cost, open-source platform for AI applications, agents, and SRE experimentation.

### Phase 1 — Finish and Verify GitOps

- Push and verify all pending changes.
- Synchronize the production root Application.
- Verify child Application health.
- Confirm OpenBao SecretStore and ESO integration.
- Maintain accurate repository documentation.

### Phase 2 — Infrastructure Hardening

- Establish default-deny NetworkPolicies.
- Explicitly allow required DNS, Kubernetes, OpenBao, and ESO traffic.
- Review service accounts and RBAC.
- Review pod resource requests and limits.
- Establish routine disk-usage monitoring across all nodes.

### Phase 3 — OpenBao Production Readiness

- Establish a repeatable unseal procedure.
- Document initialization and recovery procedures.
- Implement Raft snapshot backups.
- Test recovery procedures.
- Create application-specific policies and authentication roles.
- Remove the integration-test secret when finished.

### Phase 4 — Monitoring and Observability

- Deploy Prometheus.
- Deploy Grafana.
- Deploy Alertmanager.
- Deploy Node Exporter.
- Build Kubernetes node, pod, storage, and application dashboards.

### Phase 5 — AI Platform Foundation

- Deploy FreeLLMAPI.
- Configure provider failover.
- Implement usage accounting and a SQLite ledger.
- Store provider credentials in OpenBao.
- Deliver credentials through ESO.
- Deploy LLM Council Plus.

### Phase 6 — AI Agents and Automation

- Deploy AutoGen.
- Configure MCP integrations.
- Integrate GitHub and filesystem tools.
- Implement GitHub Actions security gates.
- Require human approval before production deployment.
- Integrate security scanning and automated validation.

---

## 10. Project Principles

The project follows these principles:

- Open-source software wherever practical.
- Zero-cost or near-zero-cost operation.
- Declarative infrastructure management.
- Git as the source of truth.
- Argo CD for continuous reconciliation.
- Helm for applications where appropriate.
- OpenBao for centralized secrets management.
- ESO for Kubernetes secret delivery.
- Least-privilege security.
- Human approval for production changes.
- No unnecessary staging cluster for this homelab.

---

**Repository:** https://github.com/EnocGuardado/argocd
**Primary branch:** `main`
**GitOps root:** `clusters/production`

