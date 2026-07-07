# Module — `event-library/tests` (LLD)

The `event-library/tests` directory houses the unit test suite for the `event_library` module, focusing on two core contracts: that `send_event` correctly delegates event transmission to the underlying Kafka service, and that `EventContext` maintains tenant and user identifiers as expected. This module exhibits zero fan-in and zero fan-out, a characteristic signature of a leaf test harness that exercises production code without being referenced by any other module. The isolation confirms that `test_send_event.py` remains outside the runtime dependency graph, as intended for a pure testing artifact.

Notably, the module declares no public surface—no exported symbols—which aligns with the convention that test suites consume rather than provide APIs. The single collaborator, `event_library`, represents the system under test; all assertions target behaviours defined in that production module. Because this is a test-only module, readers looking for reusable infrastructure or shared test utilities will find none here; each test case is self-contained within `test_send_event.py`.

For a complete file listing and line-level detail, consult the Codebase Guide entry for `event-library/tests`, which enumerates all test files and their individual purposes within this suite.

_Domain hint: `Event-driven messaging / testing infrastructure`_

## Responsibility

Provides the unit test suite for the `event_library` module, specifically validating that `send_event` correctly delegates to the underlying Kafka event service and that `EventContext` properly manages tenant and user identifiers. This module is isolated in the dependency graph (no fan-in or fan-out), consistent with its role as a test harness rather than production code.

## At a glance

| Dimension | Value |
|---|---|
| Files | 1 |
| Public surface | 0 symbol(s) |
| Collaborators | 1 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `event-library/tests/test_send_event.py` | This file contains unit tests for the event-sending functionality in the event_library module. It… | — |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/event__library__tests.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
