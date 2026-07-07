# Module — `src/reinvention_ai_enterprise_memory/core/topic_modelers`

_Domain hint: `Enterprise knowledge/memory management — unsupervised topic modeling over document embeddings for content organization and retrieval`_

## Responsibility

Provides a pluggable topic modeling subsystem for the enterprise memory core, defining a common `BaseTopicModeler` interface and multiple strategy implementations (BERTopic, LDA, KMeans, and a no-op pass-through) that fit models on document embeddings and extract topic assignments. A `TopicModelerFactory` centralizes instantiation and registration of strategies by name, enabling downstream consumers in `core/processors` to select topic modeling behavior dynamically without coupling to a specific algorithm.

## Public surface

- `BaseTopicModeler`
- `BERTopicModeler`
- `LDATopicModeler`
- `KMeansTopicModeler`
- `NoTopicModeler`
- `TopicModelerFactory`

## Collaborators

- `src/reinvention_ai_enterprise_memory/core/processors`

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

See also: [Modules index](index.md) — every module in this run.
