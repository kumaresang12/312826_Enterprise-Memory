# Module — `k8s/base/external-services`

_Domain hint: `Kubernetes infrastructure / service networking for an enterprise-memory (LLM memory/vector store) platform`_

## Responsibility

Provides Kubernetes ExternalName Service definitions that create local DNS aliases within the `enterprise-memory` namespace for infrastructure dependencies hosted in other namespaces (`litellm`, `reinvention-infra`). By declaring `litellm`, `litellm-postgresql`, `milvus`, `minio`, and `redis` as ExternalName services, this module lets workloads in `enterprise-memory` refer to these cross-namespace backends by simple local names rather than fully-qualified cluster DNS. The module is isolated in the dependency graph (no fan-in or fan-out), consistent with it being a leaf configuration layer likely composed by a higher-level kustomization.

## Public surface

- `litellm`
- `litellm-postgresql`
- `milvus`
- `minio`
- `redis`

## Collaborators

- `litellm.litellm.svc.cluster.local`
- `litellm-postgresql.litellm.svc.cluster.local`
- `milvus.reinvention-infra.svc.cluster.local`
- `minio.reinvention-infra.svc.cluster.local`
- `redis.reinvention-infra.svc.cluster.local`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/base/external-services/litellm-postgresql.yaml` | Defines a Kubernetes ExternalName Service resource that creates a DNS alias for litellm-postgresq… | `litellm-postgresql` |
| `k8s/base/external-services/litellm.yaml` | Defines a Kubernetes ExternalName Service resource that creates a DNS alias for 'litellm' in the… | `litellm` |
| `k8s/base/external-services/milvus.yaml` | Defines a Kubernetes ExternalName Service resource that creates a DNS alias for 'milvus' in the e… | `milvus` |
| `k8s/base/external-services/minio.yaml` | Defines a Kubernetes ExternalName Service that provides a local name 'minio' in the enterprise-me… | `minio` |
| `k8s/base/external-services/redis.yaml` | Defines a Kubernetes ExternalName Service resource that creates a DNS alias mapping 'redis' withi… | `redis` |

---

See also: [Modules index](index.md) — every module in this run.
