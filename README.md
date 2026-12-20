# RKE2 Kubernetes GitOps

This repository is the source of truth for infrastructure and application configuration managed by Argo CD.

The cluster runs on a Proxmox-backed RKE2 environment and uses GitOps to manage Kubernetes infrastructure and workloads.

## Cluster Overview

| Component | Configuration |
|---|---|
| Kubernetes | RKE2 v1.37.3+rke2r1 |
| Operating System | Ubuntu 26.04.1 LTS |
| Control Plane | 3 nodes |
| Workers | 6 nodes (3 Proxmox VMs and 3 HP EliteDesk bare-metal systems) |
| GitOps | Argo CD v3.6.7 |
| Ingress | Traefik |
| Load Balancer | MetalLB |
| Certificates | cert-manager |
| Persistent Storage | local-path |
| Secrets Management | OpenBao |
| External Secrets | External Secrets Operator |

## Architecture

### GitOps

Argo CD manages the cluster using declarative manifests stored in this repository.

The production root Application references `clusters/production`, which contains the applications and infrastructure resources managed by the cluster.

### Networking and Ingress

- kube-vip provides the Kubernetes API virtual IP.
- MetalLB provides external service IP addresses.
- Traefik provides ingress routing.
- cert-manager manages TLS certificates.

### Persistent Storage

The cluster uses the local-path provisioner for dynamically provisioned persistent volumes.

### Secrets Management

OpenBao provides centralized secrets management using its KV v2 secrets engine and Raft storage.

External Secrets Operator (ESO) integrates Kubernetes workloads with OpenBao.

The integration uses:

- Kubernetes authentication between ESO and OpenBao.
- A dedicated OpenBao role bound to the ESO service account and namespace.
- The `eso-read` policy for read-only access to the `secret/data/*` and `secret/metadata/*` paths.
- A ConfigMap containing the OpenBao CA certificate for TLS verification.
- A namespaced SecretStore named `openbao`.

ESO authenticates using short-lived tokens obtained through Kubernetes service account token requests. No static OpenBao root token is stored in Kubernetes for this integration.

The SecretStore is managed through its own Argo CD Application and is synchronized after ESO and its CRDs are available.

## Repository Structure

```text
.
├── bootstrap/
│   └── root-application.yaml
├── clusters/
│   └── production/
│       ├── kustomization.yaml
│       ├── nginx.yaml
│       ├── local-path-provisioner.yaml
│       ├── openbao-certificates.yaml
│       ├── openbao.yaml
│       ├── external-secrets.yaml
│       ├── external-secrets-token-rbac.yaml
│       └── openbao-secret-store.yaml
├── infrastructure/
│   ├── openbao/
│   └── external-secrets/
│       ├── kustomization.yaml
│       ├── secret-store.yaml
│       └── values.yaml
└── applications/
    └── nginx/
```

## GitOps Workflow

1. Make configuration changes locally.
2. Review the changes and validate manifests.
3. Run `git diff --check`.
4. Commit and push changes to the Git repository.
5. Allow Argo CD to detect the repository changes.
6. Review application health and synchronization status.
7. Manually synchronize applications when deployment ordering requires it.

## Security

- Never commit plaintext credentials, tokens, unseal shares, or private keys.
- Never expose OpenBao initialization files or root tokens in terminal output.
- Use least-privilege policies for service integrations.
- Prefer short-lived authentication tokens over static credentials.
- Keep TLS verification enabled for internal service communication.
- Review Git changes before synchronization.
- Protect the main branch and require review before production changes.

