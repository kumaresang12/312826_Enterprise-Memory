# Module — `event-library`

_Domain hint: `Event streaming / Kafka messaging infrastructure`_

## Responsibility

Packages and distributes `reinvention-ai-kafka`, a reusable Kafka producer library intended to be shared across Reinvention AI modules for publishing events to Kafka topics. This module is currently isolated in the dependency graph (no in-repo consumers or dependencies detected), suggesting it is a standalone, installable package meant to be pulled in as an external dependency by other services rather than imported directly within this repository.

## Public surface

- `reinvention-ai-kafka`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `event-library/README.md` | This README documents the reinvention-ai-kafka package, a reusable Kafka producer library for Rei… | — |
| `event-library/pyproject.toml` | Defines the Python package build configuration for reinvention-ai-kafka, specifying project metad… | `reinvention-ai-kafka` |

---

See also: [Modules index](index.md) — every module in this run.
