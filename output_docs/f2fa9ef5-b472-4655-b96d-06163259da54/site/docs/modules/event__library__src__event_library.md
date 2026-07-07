# Module — `event-library/src/event_library`

_Domain hint: `Event-driven messaging / Kafka event publishing infrastructure`_

## Responsibility

Provides a self-contained Kafka event publishing library that offers a high-level async `send_event` helper for emitting enriched, context-aware events. It handles JWT-based context extraction, event validation and sanitization via Pydantic models, singleton Kafka producer lifecycle management, and topic routing derived from event types. Configuration (bootstrap servers, topic prefix) is loaded from environment variables. The module is isolated in the dependency graph, meaning it is a standalone utility package intended to be imported by external services.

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

See also: [Modules index](index.md) — every module in this run.
