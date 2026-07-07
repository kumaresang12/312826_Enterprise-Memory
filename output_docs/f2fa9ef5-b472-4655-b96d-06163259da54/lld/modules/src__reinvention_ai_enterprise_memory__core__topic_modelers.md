# Module — `src/reinvention_ai_enterprise_memory/core/topic_modelers` (LLD)

The `src/reinvention_ai_enterprise_memory/core/topic_modelers` module encapsulates a pluggable topic modeling subsystem, decoupling strategy selection from document processing workflows. It defines `BaseTopicModeler` as the abstract contract and ships four concrete implementations—`BERTopicModeler`, `LDATopicModeler`, `KMeansTopicModeler`, and `NoTopicModeler`—each wrapping a distinct algorithm or opting out entirely. The `TopicModelerFactory` acts as a centralized registry, allowing callers in `core/processors` to instantiate strategies by name without import-time coupling to every variant. This design preserves fan-out discipline: the module has zero outbound dependencies and a fan-in of one, making it a pure leaf in the dependency graph.

Because `core/processors` is both the sole dependent and the sole collaborator, the boundary is tight but introduces a potential circularity risk if processors later expose artifacts that topic modelers consume. Currently no such loop exists, and the public surface of six symbols cleanly exposes the factory plus the base class and all four strategies. The single-consumer fan-in means changes ripple to exactly one call site, simplifying impact analysis but also signaling that broader adoption may require new integration points or configuration hooks.

For the complete file inventory and per-file purpose statements inside this module, consult the **Codebase Guide** entry for `src/reinvention_ai_enterprise_memory/core/topic_modelers`.

_Domain hint: `Enterprise knowledge/memory management — unsupervised topic modeling over document embeddings for content organization and retrieval`_

## Responsibility

Provides a pluggable topic modeling subsystem for the enterprise memory core, defining a common `BaseTopicModeler` interface and multiple strategy implementations (BERTopic, LDA, KMeans, and a no-op pass-through) that fit models on document embeddings and extract topic assignments. A `TopicModelerFactory` centralizes instantiation and registration of strategies by name, enabling downstream consumers in `core/processors` to select topic modeling behavior dynamically without coupling to a specific algorithm.

## At a glance

| Dimension | Value |
|---|---|
| Files | 7 |
| Public surface | 6 symbol(s) |
| Collaborators | 1 |
| Fan-in | 1 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `BaseTopicModeler`
- `BERTopicModeler`
- `LDATopicModeler`
- `KMeansTopicModeler`
- `NoTopicModeler`
- `TopicModelerFactory`

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`src/reinvention_ai_enterprise_memory/core/processors`](./src__reinvention_ai_enterprise_memory__core__processors.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/core/topic_modelers/__init__.py` | This is the topic modelers package initializer that aggregates and exports all topic modeling imp… | `base_topic_modeler`, `bertopic_modeler`, `lda_modeler`, … (+3) |
| `src/reinvention_ai_enterprise_memory/core/topic_modelers/base_topic_modeler.py` | This file defines the abstract base class BaseTopicModeler that establishes the interface for top… | `BaseTopicModeler` |
| `src/reinvention_ai_enterprise_memory/core/topic_modelers/bertopic_modeler.py` | This file provides a BERTopic-based topic modeling implementation that wraps the BERTopic library… | `BERTopicModeler` |
| `src/reinvention_ai_enterprise_memory/core/topic_modelers/kmeans_modeler.py` | Implements a KMeans clustering-based topic modeler that groups documents into topics using K-mean… | `KMeansTopicModeler` |
| `src/reinvention_ai_enterprise_memory/core/topic_modelers/lda_modeler.py` | This file implements an LDA (Latent Dirichlet Allocation) topic modeling class that extends BaseT… | `LDATopicModeler` |
| `src/reinvention_ai_enterprise_memory/core/topic_modelers/no_topic_modeler.py` | Provides a no-op topic modeler implementation that bypasses actual topic modeling by treating eac… | `NoTopicModeler` |
| `src/reinvention_ai_enterprise_memory/core/topic_modelers/topic_modeler_factory.py` | This file implements a factory pattern for creating topic modeler instances. It provides a centra… | `TopicModelerFactory` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__core__topic_modelers.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
