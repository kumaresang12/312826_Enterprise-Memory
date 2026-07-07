# Module — `k8s/overlays/sandbox` (LLD)

The `k8s/overlays/sandbox` module serves as the Kustomize overlay for the sandbox Kubernetes environment, applying restrictive resource constraints and replica limits atop the shared base manifests located at `../../base`. Its public surface consists of three YAML files—`kustomization.yaml`, `deployment-patch.yaml`, and `hpa-patch.yaml`—that together lock the deployment to a single replica with minimal CPU and memory allocations, and cap horizontal autoscaling between 1 and 2 replicas. This configuration is explicitly tailored for development or low-traffic testing workloads where production-scale infrastructure would be wasteful.

With zero fan-in and zero fan-out within the codebase's module graph, `k8s/overlays/sandbox` is a leaf module in the dependency structure. No other module depends on its patches, and it depends on no programmatic code—only the declarative base manifests it references via the Kustomize `resources` field. This isolation is typical of environment-specific overlays, which exist solely to specialize deployment topology without coupling to application logic. The absence of dependent modules confirms that sandbox configuration changes remain local and cannot ripple through the system.

For the complete file inventory and per-file purpose statements within this module, consult the **Codebase Guide** entry for `k8s/overlays/sandbox`.

_Domain hint: `Kubernetes deployment configuration / infrastructure-as-code (sandbox environment)`_

## Responsibility

Defines the Kustomize overlay for the sandbox Kubernetes environment, layering environment-specific patches on top of the base manifests to constrain the deployment to a single replica with minimal CPU/memory resources and cap autoscaling between 1 and 2 replicas, suitable for development or testing workloads. This module is isolated in the dependency graph and consumes only the shared `../../base` manifests.

## At a glance

| Dimension | Value |
|---|---|
| Files | 3 |
| Public surface | 3 symbol(s) |
| Collaborators | 1 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `kustomization.yaml`
- `deployment-patch.yaml`
- `hpa-patch.yaml`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/overlays/sandbox/deployment-patch.yaml` | Provides Kustomize patches for the sandbox deployment environment, configuring it with a single r… | `Deployment patch configuration` |
| `k8s/overlays/sandbox/hpa-patch.yaml` | Defines a Kustomize patch for the HorizontalPodAutoscaler resource in the sandbox environment, co… | `HorizontalPodAutoscaler patch configuration` |
| `k8s/overlays/sandbox/kustomization.yaml` | Kustomize overlay configuration for the sandbox environment that references base Kubernetes resou… | `Kustomized Kubernetes manifests for sandbox environment` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/k8s__overlays__sandbox.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
