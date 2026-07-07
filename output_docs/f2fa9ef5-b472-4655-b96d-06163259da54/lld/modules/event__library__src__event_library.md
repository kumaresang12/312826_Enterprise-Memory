# Module — `event-library/src/event_library` (LLD)

The `event-library/src/event_library` module provides a self-contained Kafka event publishing library with a high-level async `send_event` helper for emitting enriched, context-aware events. It handles JWT-based context extraction via `event_context_from_jwt`, event validation and sanitization through Pydantic models (`KafkaEvent`), singleton Kafka producer lifecycle management (`KafkaPublishService`), and topic routing derived from event types. Configuration—bootstrap servers, topic prefix—is loaded from environment variables through the `Settings` class. The public surface exposes seven symbols: `send_event`, `Settings`, `EventContext`, `KafkaEvent`, `KafkaEventService`, `event_context_from_jwt`, and `KafkaPublishService`.

This module exhibits zero fan-in and zero fan-out, making it a true leaf module isolated in the dependency graph. It holds no collaborators and no dependent modules within the analyzed codebase, indicating it is a standalone utility package intended to be imported by external services or sibling projects. The lack of internal dependencies simplifies testing and deployment, but also means consumers must understand the full contract—JWT structure, event schema, Kafka connection parameters—without in-tree examples or integration seams.

For the four files that implement event enrichment (`event_service.py`), producer singleton management (`publish_service.py`), configuration (`config.py`), and the exported convenience façade (`__init__.py`), see the **Codebase Guide** entry for `event-library/src/event_library`.

_Domain hint: `Event-driven messaging / Kafka event publishing infrastructure`_

## Responsibility

Provides a self-contained Kafka event publishing library that offers a high-level async `send_event` helper for emitting enriched, context-aware events. It handles JWT-based context extraction, event validation and sanitization via Pydantic models, singleton Kafka producer lifecycle management, and topic routing derived from event types. Configuration (bootstrap servers, topic prefix) is loaded from environment variables. The module is isolated in the dependency graph, meaning it is a standalone utility package intended to be imported by external services.

## At a glance

| Dimension | Value |
|---|---|
| Files | 4 |
| Public surface | 7 symbol(s) |
| Collaborators | 0 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `send_event`
- `Settings`
- `EventContext`
- `KafkaEvent`
- `KafkaEventService`
- `event_context_from_jwt`
- `KafkaPublishService`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `event-library/src/event_library/__init__.py` | This file serves as the main entry point for the event_library package, providing a high-level as… | `send_event` |
| `event-library/src/event_library/config.py` | Provides centralized configuration management for the event library, specifically Kafka connectio… | `Settings` |
| `event-library/src/event_library/event_service.py` | This file implements the event service responsible for enriching, sanitizing, and publishing stru… | `EventContext`, `KafkaEvent`, `KafkaEventService`, … (+1) |
| `event-library/src/event_library/publish_service.py` | Provides a Kafka-based event publishing service that manages a singleton producer, publishes even… | `KafkaPublishService`, `_topic_from_event_type`, `_sub_topic_from_event_type`, … (+2) |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/event__library__src__event_library.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
