# Module — `event-library` (LLD)

The `event-library` module packages `reinvention-ai-kafka`, a reusable Kafka producer library designed to be shared across Reinvention AI services for publishing events to Kafka topics. With a fan-in and fan-out of zero, this module is a leaf—it depends on no other in-repo modules and no other modules within this repository consume it directly. The isolation suggests `event-library` is intended as a standalone, installable package that sibling services pull in as an external dependency rather than importing via relative paths, a pattern common for shared infrastructure libraries maintained in a monorepo but distributed through a package registry.

The public surface exposes a single top-level symbol, `reinvention-ai-kafka`, which encapsulates the producer abstraction. The two files (`README.md` and `pyproject.toml`) confirm this is a packaging module rather than an application module: the `pyproject.toml` defines build metadata and dependencies, while the README provides usage documentation for downstream consumers. The absence of collaborators or dependents within the substrate means any coupling or side-effect surface lies outside this repository's boundary, in the services that install the package at runtime. This design keeps the event-streaming infrastructure decoupled from application logic, but readers should verify whether in-repo services genuinely consume `reinvention-ai-kafka` via external dependency declaration or if the zero fan-in indicates the library is orphaned or underutilized.

For the complete file listing and per-file summaries, see the Codebase Guide entry for `event-library`.

_Domain hint: `Event streaming / Kafka messaging infrastructure`_

## Responsibility

Packages and distributes `reinvention-ai-kafka`, a reusable Kafka producer library intended to be shared across Reinvention AI modules for publishing events to Kafka topics. This module is currently isolated in the dependency graph (no in-repo consumers or dependencies detected), suggesting it is a standalone, installable package meant to be pulled in as an external dependency by other services rather than imported directly within this repository.

## At a glance

| Dimension | Value |
|---|---|
| Files | 2 |
| Public surface | 1 symbol(s) |
| Collaborators | 0 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `reinvention-ai-kafka`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `event-library/README.md` | This README documents the reinvention-ai-kafka package, a reusable Kafka producer library for Rei… | — |
| `event-library/pyproject.toml` | Defines the Python package build configuration for reinvention-ai-kafka, specifying project metad… | `reinvention-ai-kafka` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/event__library.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
