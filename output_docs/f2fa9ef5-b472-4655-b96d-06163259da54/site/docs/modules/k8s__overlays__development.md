# Module — `k8s/overlays/development`

_Domain hint: `Kubernetes deployment configuration / DevOps infrastructure for development environment`_

## Responsibility

Provides a Kustomize overlay for deploying the enterprise-memory-app to the development Kubernetes environment. It composes the base manifests with environment-specific patches that reduce replica counts and adjust resource limits (via `deployment-patch.yaml`) and constrain HorizontalPodAutoscaler scaling bounds to 2–5 replicas (via `hpa-patch.yaml`). This module is isolated in the code dependency graph and is consumed by Kustomize/kubectl tooling rather than other source modules.

## Public surface

- `kustomization.yaml`
- `deployment-patch.yaml`
- `hpa-patch.yaml`
- `enterprise-memory-app Deployment patch`
- `enterprise-memory-app HorizontalPodAutoscaler patch`

## Collaborators

- `k8s base resources (referenced by kustomization.yaml)`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/overlays/development/deployment-patch.yaml` | Defines a Kubernetes deployment patch configuration for the development environment, specifying r… | `Deployment resource configuration` |
| `k8s/overlays/development/hpa-patch.yaml` | Defines a Kubernetes HorizontalPodAutoscaler patch for the development environment, configuring r… | `HorizontalPodAutoscaler` |
| `k8s/overlays/development/kustomization.yaml` | Kustomize overlay configuration for the development environment. It references base Kubernetes re… | `Kustomized Kubernetes manifests for development environment` |

---

See also: [Modules index](index.md) — every module in this run.
