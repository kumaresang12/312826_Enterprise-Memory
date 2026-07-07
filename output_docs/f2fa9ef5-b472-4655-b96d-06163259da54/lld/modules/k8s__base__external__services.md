# Module — `k8s/base/external-services` (LLD)

The `k8s/base/external-services` module provides a narrow set of ExternalName Service definitions that bridge namespace boundaries in the cluster, allowing workloads in the `enterprise-memory` namespace to reference infrastructure backends—`litellm`, `litellm-postgresql`, `milvus`, `minio`, and `redis`—by simple local names instead of fully-qualified DNS paths into `litellm.svc.cluster.local` and `reinvention-infra.svc.cluster.local`. Each of the five files (`litellm.yaml`, `milvus.yaml`, etc.) declares a single ExternalName Service resource, exposing a clean public surface with no code dependencies or side-effect logic beyond the Kubernetes API object definitions themselves.

The module sits at zero fan-in and zero fan-out, meaning no other tracked module depends on it or is depended upon by it—a hallmark of a leaf configuration layer composed by a higher-level kustomization root outside the tracked source tree. This isolation is appropriate: ExternalName Services carry no runtime logic and exist purely to alias DNS entries, so coupling would signal a layering violation. The collaborators list enumerates the five external FQDN targets, confirming that all infrastructure dependencies are routed through stable, namespace-scoped service names rather than hardcoded endpoints.

For the file-by-file breakdown and kustomization context, see the **Codebase Guide** entry for `k8s/base/external-services`.

_Domain hint: `Kubernetes infrastructure / service networking for an enterprise-memory (LLM memory/vector store) platform`_

## Responsibility

Provides Kubernetes ExternalName Service definitions that create local DNS aliases within the `enterprise-memory` namespace for infrastructure dependencies hosted in other namespaces (`litellm`, `reinvention-infra`). By declaring `litellm`, `litellm-postgresql`, `milvus`, `minio`, and `redis` as ExternalName services, this module lets workloads in `enterprise-memory` refer to these cross-namespace backends by simple local names rather than fully-qualified cluster DNS. The module is isolated in the dependency graph (no fan-in or fan-out), consistent with it being a leaf configuration layer likely composed by a higher-level kustomization.

## At a glance

| Dimension | Value |
|---|---|
| Files | 5 |
| Public surface | 5 symbol(s) |
| Collaborators | 5 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `litellm`
- `litellm-postgresql`
- `milvus`
- `minio`
- `redis`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/base/external-services/litellm-postgresql.yaml` | Defines a Kubernetes ExternalName Service resource that creates a DNS alias for litellm-postgresq… | `litellm-postgresql` |
| `k8s/base/external-services/litellm.yaml` | Defines a Kubernetes ExternalName Service resource that creates a DNS alias for 'litellm' in the… | `litellm` |
| `k8s/base/external-services/milvus.yaml` | Defines a Kubernetes ExternalName Service resource that creates a DNS alias for 'milvus' in the e… | `milvus` |
| `k8s/base/external-services/minio.yaml` | Defines a Kubernetes ExternalName Service that provides a local name 'minio' in the enterprise-me… | `minio` |
| `k8s/base/external-services/redis.yaml` | Defines a Kubernetes ExternalName Service resource that creates a DNS alias mapping 'redis' withi… | `redis` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/k8s__base__external__services.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
