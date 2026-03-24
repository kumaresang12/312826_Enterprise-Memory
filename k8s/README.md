# Enterprise Memory K8s Manifests

This folder contains Kubernetes manifests for the `enterprise-memory` service.

## Important: Deployment Source of Truth

Actual deployment resources are controlled by:

- `kustomization.yaml`

Only resources listed under `resources:` in `kustomization.yaml` are applied.

## External Service Mode (Current)

Current deployment is configured to use shared EKS services through
`ExternalName` aliases in:

- `external-services/litellm.yaml`
- `external-services/litellm-postgresql.yaml`
- `external-services/redis.yaml`
- `external-services/minio.yaml`
- `external-services/milvus.yaml`

This means `enterprise-memory` reuses existing services instead of creating new
instances for those dependencies.

## Reference-Only Local Manifests

Local manifests for dependencies (for example, for services such as LiteLLM,
Redis, MinIO, Milvus, or related components) may be kept in this repository
for reference or rollback purposes. These manifests are not currently applied
by `kustomization.yaml` unless they are explicitly added under `resources:`.
If you want to deploy any of these local stacks again, explicitly add their
manifest files back into `kustomization.yaml`.
