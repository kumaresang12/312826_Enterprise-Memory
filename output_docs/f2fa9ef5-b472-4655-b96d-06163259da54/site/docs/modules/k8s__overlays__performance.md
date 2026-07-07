# Module — `k8s/overlays/performance`

_Domain hint: `Kubernetes deployment configuration / performance environment infrastructure`_

## Responsibility

Kustomize overlay that customizes the base Kubernetes manifests for the performance environment of the `enterprise-memory-app`. It patches the Deployment to run 3 replicas with elevated CPU/memory limits, adjusts the HorizontalPodAutoscaler to scale between 3 and 10 replicas, and tunes the PodDisruptionBudget to preserve availability during voluntary disruptions. The graph indicates this module is isolated — it is consumed by `kubectl`/`kustomize` tooling rather than by other code modules.

## Public surface

- `kustomization.yaml`
- `deployment-patch.yaml`
- `hpa-patch.yaml`
- `pdb-patch.yaml`

## Collaborators

- `k8s/base`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/overlays/performance/deployment-patch.yaml` | Kubernetes overlay patch file for the performance environment that modifies the enterprise-memory… | — |
| `k8s/overlays/performance/hpa-patch.yaml` | Defines a Kustomize patch for the HorizontalPodAutoscaler resource in the performance overlay, co… | `HPA patch configuration for enterprise-memory-app` |
| `k8s/overlays/performance/kustomization.yaml` | Defines a Kustomize overlay for the performance environment, applying base Kubernetes resources w… | `Customized Kubernetes manifests for performance environment` |
| `k8s/overlays/performance/pdb-patch.yaml` | Defines a PodDisruptionBudget configuration patch for the performance overlay, specifying availab… | `PodDisruptionBudget` |

---

See also: [Modules index](index.md) — every module in this run.
