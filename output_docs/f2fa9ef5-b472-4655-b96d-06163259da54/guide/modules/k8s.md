# Module — `k8s`

_Domain hint: `Infrastructure / Kubernetes deployment configuration for the enterprise-memory service`_

## Responsibility

Provides the Kubernetes deployment configuration for the enterprise-memory service using Kustomize. This isolated module contains a `kustomization.yaml` that references `base` resources for building customizable Kubernetes manifests, along with a README documenting external service dependencies and deployment practices.

## Public surface

- `kustomization.yaml`
- `base`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/README.md` | Documents the Kubernetes deployment configuration for the enterprise-memory service, explaining e… | — |
| `k8s/kustomization.yaml` | This Kustomization configuration file defines a declarative structure for managing Kubernetes man… | `Kustomization manifest referencing base resources` |

---

See also: [Modules index](index.md) — every module in this run.
