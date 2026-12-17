
# RKE2 Kubernetes GitOps

This repository is the source of truth for infrastructure and application configuration managed by Argo CD.

## Cluster Overview

| Component | Configuration |
|---|---|
| Kubernetes | RKE2 v1.37.3 |
| Control Plane | 3 nodes |
| Workers | 3 nodes |
| GitOps | Argo CD v3.6.7 |
| Ingress | Traefik |
| Load Balancer | MetalLB |
| Certificates | cert-manager |

## Repository Structure

```text
infrastructure/
  metallb/
  cert-manager/
  traefik/

applications/
  nginx/
  monitoring/

clusters/
  production/
```

## GitOps Workflow

1. Make configuration changes locally.
2. Review and validate changes.
3. Commit and push to GitHub.
4. Argo CD detects repository changes.
5. Review synchronization before applying changes.

## Security

- Never commit plaintext credentials, tokens, or private keys.
- Use Kubernetes Secrets or an encrypted secrets-management solution.
- Review changes before enabling automated synchronization.

