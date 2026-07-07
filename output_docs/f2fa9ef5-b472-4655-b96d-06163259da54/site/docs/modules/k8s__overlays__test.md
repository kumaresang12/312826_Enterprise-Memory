# Module — `k8s/overlays/test`

_Domain hint: `Kubernetes deployment configuration / test environment infrastructure for enterprise-memory-app`_

## Responsibility

Defines the Kustomize overlay for the test environment of the enterprise-memory-app, composing base Kubernetes manifests with test-specific patches that set replica counts (2 replicas baseline, scaling 2-5 via HPA) and constrained CPU/memory resource requests and limits. This overlay is isolated in the module graph and consumed directly by Kustomize/kubectl tooling rather than other code modules.

## Public surface

- `kustomization.yaml`
- `deployment-patch.yaml`
- `hpa-patch.yaml`
- `enterprise-memory-app (Deployment patch)`
- `enterprise-memory-app (HorizontalPodAutoscaler patch)`

## Collaborators

- `k8s/base`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/overlays/test/deployment-patch.yaml` | Provides a Kustomize patch for the test environment that overrides the enterprise-memory-app depl… | `Deployment patch configuration for enterprise-memory-app` |
| `k8s/overlays/test/hpa-patch.yaml` | Provides a Kustomize patch for the HorizontalPodAutoscaler in the test environment, configuring t… | `HorizontalPodAutoscaler` |
| `k8s/overlays/test/kustomization.yaml` | Kustomize configuration file that defines test environment overlays by referencing base resources… | `Kustomized Kubernetes manifests for test environment` |

---

See also: [Modules index](index.md) — every module in this run.
