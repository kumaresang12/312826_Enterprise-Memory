# Module — `k8s/overlays/performance` (LLD)

The `k8s/overlays/performance` module carries responsibility for tailoring the base Kubernetes manifests to the performance environment's requirements, applying strategic resource and availability tuning via Kustomize patches. It references `k8s/base` as its sole collaborator, overlaying `deployment-patch.yaml` to enforce 3 replicas with elevated CPU and memory limits, `hpa-patch.yaml` to define a 3–10 replica autoscaling band, and `pdb-patch.yaml` to constrain voluntary disruptions and preserve uptime. This composition pattern is typical for environment-specific overlays: the module exports no programmatic surface to other code modules—its public surface consists entirely of declarative YAML artifacts consumed by `kubectl` and `kustomize` tooling at deploy time.

Both fan-in and fan-out read zero because the module sits outside the application's runtime dependency graph; no application code imports it, and it imports no application code. The four files (`kustomization.yaml`, `deployment-patch.yaml`, `hpa-patch.yaml`, `pdb-patch.yaml`) together represent a complete, self-contained overlay with no degraded files. Engineers reviewing or modifying performance-environment scaling behaviour should focus on the HPA thresholds and replica bounds in `hpa-patch.yaml` and the resource requests in `deployment-patch.yaml`, as these govern autoscaling trigger points and pod scheduling constraints.

For the complete file listing and line-by-line breakdown of each patch, consult the Codebase Guide entry for `k8s/overlays/performance`.

_Domain hint: `Kubernetes deployment configuration / performance environment infrastructure`_

## Responsibility

Kustomize overlay that customizes the base Kubernetes manifests for the performance environment of the `enterprise-memory-app`. It patches the Deployment to run 3 replicas with elevated CPU/memory limits, adjusts the HorizontalPodAutoscaler to scale between 3 and 10 replicas, and tunes the PodDisruptionBudget to preserve availability during voluntary disruptions. The graph indicates this module is isolated — it is consumed by `kubectl`/`kustomize` tooling rather than by other code modules.

## At a glance

| Dimension | Value |
|---|---|
| Files | 4 |
| Public surface | 4 symbol(s) |
| Collaborators | 1 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `kustomization.yaml`
- `deployment-patch.yaml`
- `hpa-patch.yaml`
- `pdb-patch.yaml`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/overlays/performance/deployment-patch.yaml` | Kubernetes overlay patch file for the performance environment that modifies the enterprise-memory… | — |
| `k8s/overlays/performance/hpa-patch.yaml` | Defines a Kustomize patch for the HorizontalPodAutoscaler resource in the performance overlay, co… | `HPA patch configuration for enterprise-memory-app` |
| `k8s/overlays/performance/kustomization.yaml` | Defines a Kustomize overlay for the performance environment, applying base Kubernetes resources w… | `Customized Kubernetes manifests for performance environment` |
| `k8s/overlays/performance/pdb-patch.yaml` | Defines a PodDisruptionBudget configuration patch for the performance overlay, specifying availab… | `PodDisruptionBudget` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/k8s__overlays__performance.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
