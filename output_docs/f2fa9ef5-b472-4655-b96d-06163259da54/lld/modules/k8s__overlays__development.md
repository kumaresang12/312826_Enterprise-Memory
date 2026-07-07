# Module — `k8s/overlays/development` (LLD)

The `k8s/overlays/development` directory implements a Kustomize overlay that composes base Kubernetes manifests with development-specific resource constraints and scaling policies. Its public surface comprises `kustomization.yaml`, which references the base layer, plus two strategic merge patches: `deployment-patch.yaml` reduces replica counts and tightens memory limits for the `enterprise-memory-app` Deployment, while `hpa-patch.yaml` restricts the HorizontalPodAutoscaler to a 2–5 replica window suitable for lower-traffic environments.

This module exhibits zero fan-in and zero fan-out at the source-code level because it consumes the base manifests declaratively through Kustomize's patching mechanism rather than through direct imports or symbolic references that the dependency graph can trace. It has one collaborator—the `k8s/base` resources—surfaced only in `kustomization.yaml`'s `bases` field, making it a leaf in the deployment configuration tree. The isolation means changes here affect only the development cluster; no other overlay or source module depends on these patches.

For the three files that realize this overlay and their detailed purposes, consult the **Codebase Guide** entry for `k8s/overlays/development`.

_Domain hint: `Kubernetes deployment configuration / DevOps infrastructure for development environment`_

## Responsibility

Provides a Kustomize overlay for deploying the enterprise-memory-app to the development Kubernetes environment. It composes the base manifests with environment-specific patches that reduce replica counts and adjust resource limits (via `deployment-patch.yaml`) and constrain HorizontalPodAutoscaler scaling bounds to 2–5 replicas (via `hpa-patch.yaml`). This module is isolated in the code dependency graph and is consumed by Kustomize/kubectl tooling rather than other source modules.

## At a glance

| Dimension | Value |
|---|---|
| Files | 3 |
| Public surface | 5 symbol(s) |
| Collaborators | 1 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `kustomization.yaml`
- `deployment-patch.yaml`
- `hpa-patch.yaml`
- `enterprise-memory-app Deployment patch`
- `enterprise-memory-app HorizontalPodAutoscaler patch`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/overlays/development/deployment-patch.yaml` | Defines a Kubernetes deployment patch configuration for the development environment, specifying r… | `Deployment resource configuration` |
| `k8s/overlays/development/hpa-patch.yaml` | Defines a Kubernetes HorizontalPodAutoscaler patch for the development environment, configuring r… | `HorizontalPodAutoscaler` |
| `k8s/overlays/development/kustomization.yaml` | Kustomize overlay configuration for the development environment. It references base Kubernetes re… | `Kustomized Kubernetes manifests for development environment` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/k8s__overlays__development.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
