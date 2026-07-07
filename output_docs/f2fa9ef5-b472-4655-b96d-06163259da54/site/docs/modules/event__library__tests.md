# Module — `event-library/tests`

_Domain hint: `Event-driven messaging / testing infrastructure`_

## Responsibility

Provides the unit test suite for the `event_library` module, specifically validating that `send_event` correctly delegates to the underlying Kafka event service and that `EventContext` properly manages tenant and user identifiers. This module is isolated in the dependency graph (no fan-in or fan-out), consistent with its role as a test harness rather than production code.

## Collaborators

- `event_library`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `event-library/tests/test_send_event.py` | This file contains unit tests for the event-sending functionality in the event_library module. It… | — |

---

See also: [Modules index](index.md) — every module in this run.
