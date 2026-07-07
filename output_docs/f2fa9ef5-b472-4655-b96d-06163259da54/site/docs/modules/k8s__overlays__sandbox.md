# Module — `k8s/overlays/sandbox`

_Domain hint: `Kubernetes deployment configuration / infrastructure-as-code (sandbox environment)`_

## Responsibility

Defines the Kustomize overlay for the sandbox Kubernetes environment, layering environment-specific patches on top of the base manifests to constrain the deployment to a single replica with minimal CPU/memory resources and cap autoscaling between 1 and 2 replicas, suitable for development or testing workloads. This module is isolated in the dependency graph and consumes only the shared `../../base` manifests.

## Public surface

- `kustomization.yaml`
- `deployment-patch.yaml`
- `hpa-patch.yaml`

## Collaborators

- `../../base`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/overlays/sandbox/deployment-patch.yaml` | Provides Kustomize patches for the sandbox deployment environment, configuring it with a single r… | `Deployment patch configuration` |
| `k8s/overlays/sandbox/hpa-patch.yaml` | Defines a Kustomize patch for the HorizontalPodAutoscaler resource in the sandbox environment, co… | `HorizontalPodAutoscaler patch configuration` |
| `k8s/overlays/sandbox/kustomization.yaml` | Kustomize overlay configuration for the sandbox environment that references base Kubernetes resou… | `Kustomized Kubernetes manifests for sandbox environment` |

---

See also: [Modules index](index.md) — every module in this run.
