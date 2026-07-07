# Module — `k8s/overlays/production` (LLD)

The `k8s/overlays/production` directory carries the responsibility of defining a Kustomize overlay that transforms base Kubernetes manifests into a production-ready deployment configuration. This overlay patches the deployment to run four replicas with elevated CPU and memory resource limits, configures a HorizontalPodAutoscaler to scale between 4 and 12 pods under load, and enforces a PodDisruptionBudget of at least two available pods to satisfy high-availability requirements during cluster maintenance or rolling updates.

The public surface consists entirely of YAML patch files—`deployment-patch.yaml`, `hpa-patch.yaml`, `pdb-patch.yaml`—composed by `kustomization.yaml`, which references `../../base` as its upstream. The module exhibits zero fan-in and zero fan-out in the Python dependency graph because it contains no executable code; instead, it is consumed directly by `kubectl` or CI/CD pipelines invoking `kustomize build`. Its sole collaborator is `k8s/base`, from which it inherits the canonical manifest templates.

This module sits at the edge of the system's infrastructure-as-code layer and operates independently of runtime application logic. For the four specific patch files and their internal structure, consult the Codebase Guide entry for `k8s/overlays/production`.

_Domain hint: `Kubernetes production deployment configuration / infrastructure-as-code`_

## Responsibility

Defines the Kustomize production overlay that customizes the base Kubernetes manifests for production deployment. It composes patches to scale up replicas (Deployment to 4, HPA between 4–12), increase CPU/memory resource requests and limits, and enforce a PodDisruptionBudget minimum of 2 pods for high availability. This overlay is applied via `kustomization.yaml` referencing the `../../base` manifests. The module is isolated in the dependency graph and consumed directly by Kustomize/kubectl tooling at deploy time.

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
| `k8s/overlays/production/deployment-patch.yaml` | Kustomize patch file that configures production-specific Deployment settings, overriding replicas… | `Deployment patch configuration` |
| `k8s/overlays/production/hpa-patch.yaml` | Provides a Kustomize patch for the HorizontalPodAutoscaler in the production overlay, configuring… | `HorizontalPodAutoscaler patch configuration` |
| `k8s/overlays/production/kustomization.yaml` | This file defines a Kustomize overlay configuration for the production environment. It references… | `production kustomization configuration` |
| `k8s/overlays/production/pdb-patch.yaml` | Defines a PodDisruptionBudget patch for the production Kubernetes overlay, ensuring a minimum of… | `PodDisruptionBudget` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/k8s__overlays__production.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
