# Module — `k8s/base` (LLD)

The `k8s/base` directory serves as the composition root for the enterprise memory service's Kubernetes deployment, aggregating eleven manifest files through `kustomization.yaml` into a deployable base overlay. Its public surface spans the full spectrum of production-ready primitives: `Namespace/enterprise-memory`, `Deployment/enterprise-memory-app` (which orchestrates both the FastAPI app container and a `kafka-consumer-1` sidecar with OpenTelemetry auto-instrumentation), `Service`, `Ingress` (backed by `ingress-nginx`), `HorizontalPodAutoscaler`, `PodDisruptionBudget`, `NetworkPolicy`, `ConfigMap/enterprise-memory-config` (wiring Postgres, Milvus, MinIO, Kafka, Redis, Keycloak endpoints plus upload limits), `Secret/enterprise-memory-secrets`, and `CronJob/enterprise-memory-purge` for nightly TTL cleanup. The module shows zero fan-in and zero fan-out at the module graph level, reflecting its isolated position as a deployment artifact consumed by environment-specific Kustomize overlays rather than a code dependency.

Four collaborators appear in the substrate—`src.reinvention_ai_enterprise_memory.app`, `services.kafka_consumer_service`, `jobs.purge_runner`, and the `ingress-nginx` controller—but these are runtime container references, not compile-time imports, which explains the absence of module-level edges. The deployment manifests wire together the FastAPI application, the Kafka consumer sidecar, and the purge CronJob into a cohesive runtime topology, with the `ConfigMap` and `Secret` acting as the configuration injection points. For the complete file inventory and per-manifest purpose annotations, consult the Codebase Guide entry for `k8s/base`.

_Domain hint: `Kubernetes deployment/infrastructure manifests for an enterprise memory (RAG/vector-store) service`_

## Responsibility

Provides the base Kustomize overlay of Kubernetes manifests for deploying the `enterprise-memory` application. It bundles a `Namespace`, `Deployment` (running the FastAPI app plus a `kafka-consumer-1` sidecar with OpenTelemetry auto-instrumentation), `Service`, `Ingress`, `HorizontalPodAutoscaler`, `PodDisruptionBudget`, `NetworkPolicy`, `ConfigMap` (env vars for Postgres, Milvus, MinIO, Kafka, Redis, Keycloak, OTEL, file/zip limits, etc.), `Secret` (credentials and connection strings), and a nightly TTL-purge `CronJob`, aggregated through `kustomization.yaml`. This module is isolated in the dependency graph and serves as the deployment substrate consumed by environment-specific Kustomize overlays.

## At a glance

| Dimension | Value |
|---|---|
| Files | 11 |
| Public surface | 11 symbol(s) |
| Collaborators | 4 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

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

**Related surfaces.** [Codebase Guide entry](../../guide/modules/k8s__base.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
