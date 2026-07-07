# Module — `k8s/base/kafka-topic` (LLD)

The `k8s/base/kafka-topic` module declares two Kubernetes `KafkaTopic` custom resources that provision the messaging backbone for the document ingestion pipeline: `document.ingestion.events` (the primary event stream with a 7-day retention and delete cleanup policy) and `document.ingestion.dlq` (a dead-letter queue carrying a 30-day retention window and compact cleanup policy). Both resources are exported on the public surface and are intended for deployment to clusters running the Strimzi or an equivalent Kafka operator. This module exhibits zero fan-in and zero fan-out—it holds no in-repo dependencies and no other module references it directly, making it a true leaf in the Kubernetes manifest graph.

That isolation is deliberate: infrastructure manifests typically live outside the compile-time dependency tree, applied by CI or GitOps controllers rather than composed by application code. The single YAML file (`kafka-topics.yml`) carries the full specification, so changes to retention policies, partition counts, or replication factors are self-contained. Readers seeking the file-level inventory should consult the **Codebase Guide** entry for `k8s/base/kafka-topic`, which enumerates the manifest and any future additions to this base layer.

_Domain hint: `Document ingestion messaging infrastructure (Kafka topic provisioning)`_

## Responsibility

Declares Kubernetes `KafkaTopic` custom resources that provision the Kafka topics used by the document ingestion pipeline: `document.ingestion.events` (primary event stream with 7-day retention and delete cleanup policy) and `document.ingestion.dlq` (dead-letter queue with 30-day retention and compact cleanup policy). This is an isolated base manifest layer with no in-repo module dependencies, intended to be applied to a cluster running the Strimzi (or equivalent) Kafka operator.

## At a glance

| Dimension | Value |
|---|---|
| Files | 1 |
| Public surface | 2 symbol(s) |
| Collaborators | 0 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `KafkaTopic/document.ingestion.events`
- `KafkaTopic/document.ingestion.dlq`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/base/kafka-topic/kafka-topics.yml` | Defines Kubernetes custom resources for two Kafka topics: 'document.ingestion.events' for handlin… | `KafkaTopic document.ingestion.events`, `KafkaTopic document.ingestion.dlq` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/k8s__base__kafka__topic.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
