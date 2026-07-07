# Module — `k8s/base`

_Domain hint: `Kubernetes deployment/infrastructure manifests for an enterprise memory (RAG/vector-store) service`_

## Responsibility

Provides the base Kustomize overlay of Kubernetes manifests for deploying the `enterprise-memory` application. It bundles a `Namespace`, `Deployment` (running the FastAPI app plus a `kafka-consumer-1` sidecar with OpenTelemetry auto-instrumentation), `Service`, `Ingress`, `HorizontalPodAutoscaler`, `PodDisruptionBudget`, `NetworkPolicy`, `ConfigMap` (env vars for Postgres, Milvus, MinIO, Kafka, Redis, Keycloak, OTEL, file/zip limits, etc.), `Secret` (credentials and connection strings), and a nightly TTL-purge `CronJob`, aggregated through `kustomization.yaml`. This module is isolated in the dependency graph and serves as the deployment substrate consumed by environment-specific Kustomize overlays.

## Public surface

- `kustomization.yaml`
- `Namespace/enterprise-memory`
- `Deployment/enterprise-memory-app`
- `Service/enterprise-memory-service`
- `Ingress/enterprise-memory-ingress`
- `HorizontalPodAutoscaler/enterprise-memory-app`
- `PodDisruptionBudget/enterprise-memory-app`
- `NetworkPolicy/enterprise-memory`
- `ConfigMap/enterprise-memory-config`
- `Secret/enterprise-memory-secrets`
- `CronJob/enterprise-memory-purge`

## Collaborators

- `src.reinvention_ai_enterprise_memory.app`
- `src.reinvention_ai_enterprise_memory.services.kafka_consumer_service`
- `src.reinvention_ai_enterprise_memory.jobs.purge_runner`
- `ingress-nginx`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/base/configmap.yaml` | Defines a Kubernetes ConfigMap resource that provides centralized environment variable configurat… | `APP_HOST`, `APP_PORT`, `LOG_LEVEL`, … (+66) |
| `k8s/base/deployment.yaml` | Defines a Kubernetes Deployment configuration for the enterprise memory application with 2 replic… | `Deployment`, `enterprise-memory-app`, `kafka-consumer-1` |
| `k8s/base/hpa.yaml` | Defines a Kubernetes HorizontalPodAutoscaler resource that automatically scales the enterprise-me… | `HorizontalPodAutoscaler for enterprise-memory-app` |
| `k8s/base/ingress.yaml` | Defines a Kubernetes Ingress resource named 'enterprise-memory-ingress' that routes HTTP traffic… | `enterprise-memory-ingress` |
| `k8s/base/kustomization.yaml` | Serves as the base Kustomize configuration file that aggregates all Kubernetes resource manifests… | `Kustomize base configuration for enterprise-memory` |
| `k8s/base/namespace.yaml` | Defines a Kubernetes namespace resource named 'enterprise-memory' for organizing and isolating ap… | `Namespace enterprise-memory` |
| `k8s/base/networkpolicy.yaml` | Defines a Kubernetes NetworkPolicy that restricts ingress traffic to enterprise-memory pods to on… | `NetworkPolicy resource for enterprise-memory` |
| `k8s/base/pdb.yaml` | Defines a Kubernetes PodDisruptionBudget resource that ensures high availability by maintaining a… | `PodDisruptionBudget` |
| `k8s/base/purge-cronjob.yaml` | Defines a Kubernetes CronJob resource that schedules daily purge operations at midnight UTC to re… | `CronJob` |
| `k8s/base/secrets.yaml` | Defines a Kubernetes Secret resource named 'enterprise-memory-secrets' that stores sensitive conf… | `enterprise-memory-secrets` |
| `k8s/base/service.yaml` | Defines a Kubernetes Service resource that exposes the enterprise-memory-app deployment internall… | `enterprise-memory-service` |

---

See also: [Modules index](index.md) — every module in this run.
