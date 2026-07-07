# Module — `k8s/overlays/test` (LLD)

The `k8s/overlays/test` module composes a Kustomize overlay that specializes the base Kubernetes manifests for the test environment, applying constrained resource limits and a fixed replica baseline of two pods with horizontal autoscaling between two and five. Its public surface consists of `kustomization.yaml` (which references `k8s/base` as its sole collaborator), `deployment-patch.yaml` (setting container resource requests and limits), and `hpa-patch.yaml` (configuring the HorizontalPodAutoscaler thresholds). All three files remain undegraded and carry clear configuration intent.

This module exhibits zero fan-in and zero fan-out in the module graph—it is a leaf consumed directly by `kubectl apply -k` or CI/CD tooling rather than imported by application code. The single collaborator relationship to `k8s/base` is declarative: Kustomize merges the base Deployment and HPA manifests with the patches at build time, producing environment-specific YAML for the test cluster. Because the overlay is isolated from the main codebase modules, changes to replica counts or resource thresholds remain local and do not ripple through dependency chains.

Readers seeking the complete file inventory and line-by-line purpose statements should consult the Codebase Guide entry for `k8s/overlays/test`, which enumerates all three YAML files and their specific patch semantics.

_Domain hint: `Kubernetes deployment configuration / test environment infrastructure for enterprise-memory-app`_

## Responsibility

Defines the Kustomize overlay for the test environment of the enterprise-memory-app, composing base Kubernetes manifests with test-specific patches that set replica counts (2 replicas baseline, scaling 2-5 via HPA) and constrained CPU/memory resource requests and limits. This overlay is isolated in the module graph and consumed directly by Kustomize/kubectl tooling rather than other code modules.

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
- `enterprise-memory-app (Deployment patch)`
- `enterprise-memory-app (HorizontalPodAutoscaler patch)`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/overlays/test/deployment-patch.yaml` | Provides a Kustomize patch for the test environment that overrides the enterprise-memory-app depl… | `Deployment patch configuration for enterprise-memory-app` |
| `k8s/overlays/test/hpa-patch.yaml` | Provides a Kustomize patch for the HorizontalPodAutoscaler in the test environment, configuring t… | `HorizontalPodAutoscaler` |
| `k8s/overlays/test/kustomization.yaml` | Kustomize configuration file that defines test environment overlays by referencing base resources… | `Kustomized Kubernetes manifests for test environment` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/k8s__overlays__test.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
