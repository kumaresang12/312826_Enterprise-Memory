# Module — `k8s/overlays/production`

_Domain hint: `Kubernetes production deployment configuration / infrastructure-as-code`_

## Responsibility

Defines the Kustomize production overlay that customizes the base Kubernetes manifests for production deployment. It composes patches to scale up replicas (Deployment to 4, HPA between 4–12), increase CPU/memory resource requests and limits, and enforce a PodDisruptionBudget minimum of 2 pods for high availability. This overlay is applied via `kustomization.yaml` referencing the `../../base` manifests. The module is isolated in the dependency graph and consumed directly by Kustomize/kubectl tooling at deploy time.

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
| `k8s/overlays/production/deployment-patch.yaml` | Kustomize patch file that configures production-specific Deployment settings, overriding replicas… | `Deployment patch configuration` |
| `k8s/overlays/production/hpa-patch.yaml` | Provides a Kustomize patch for the HorizontalPodAutoscaler in the production overlay, configuring… | `HorizontalPodAutoscaler patch configuration` |
| `k8s/overlays/production/kustomization.yaml` | This file defines a Kustomize overlay configuration for the production environment. It references… | `production kustomization configuration` |
| `k8s/overlays/production/pdb-patch.yaml` | Defines a PodDisruptionBudget patch for the production Kubernetes overlay, ensuring a minimum of… | `PodDisruptionBudget` |

---

See also: [Modules index](index.md) — every module in this run.
