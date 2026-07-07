# Module — `k8s/base/kafka-topic`

_Domain hint: `Document ingestion messaging infrastructure (Kafka topic provisioning)`_

## Responsibility

Declares Kubernetes `KafkaTopic` custom resources that provision the Kafka topics used by the document ingestion pipeline: `document.ingestion.events` (primary event stream with 7-day retention and delete cleanup policy) and `document.ingestion.dlq` (dead-letter queue with 30-day retention and compact cleanup policy). This is an isolated base manifest layer with no in-repo module dependencies, intended to be applied to a cluster running the Strimzi (or equivalent) Kafka operator.

## Public surface

- `KafkaTopic/document.ingestion.events`
- `KafkaTopic/document.ingestion.dlq`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `k8s/base/kafka-topic/kafka-topics.yml` | Defines Kubernetes custom resources for two Kafka topics: 'document.ingestion.events' for handlin… | `KafkaTopic document.ingestion.events`, `KafkaTopic document.ingestion.dlq` |

---

See also: [Modules index](index.md) — every module in this run.
