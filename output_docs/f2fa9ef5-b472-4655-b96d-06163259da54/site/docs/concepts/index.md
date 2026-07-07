# Multi-tenant enterprise document memory and retrieval-augmented generation (RAG) for consulting/reinvention assets Documentation — Concepts

<!-- alpha8-narrative:overview -->
## Overview

This page catalogs the 47 distinct bounded contexts and capabilities identified across the codebase. Each entry names a coherent area of responsibility—from infrastructure and CI/CD automation to quality assurance and test fixture management—and describes the role it plays in the larger system.

The substrate reveals a dual focus: production infrastructure for an Enterprise Memory service built on retrieval-augmented generation, and a comprehensive quality assurance apparatus. The root capability anchors the RAG infrastructure itself, while parallel contexts like `workflows` handle CI/CD automation and `RIAI-698` implements a 14-scenario integration test suite covering single and batch file ingestion. The `QATests` and `testData` capabilities provide API testing documentation and static fixtures in multiple document formats, respectively, signaling a deliberate investment in testability alongside core service logic.

Use the table below to explore each context in detail, noting where domain boundaries align with organizational concerns like testing, configuration, and deployment automation. The descriptions clarify what each capability owns and how it relates to adjacent areas of the system.
<!-- /alpha8-narrative:overview -->
Domain-level view of the system: bounded contexts, business capabilities, the actors who use them, and a narrative data model. Companion to the technical Reference surface — same source data, different framing for a non-technical reader.

| Area | Count | Page |
|---|---|---|
| Bounded contexts | 47 | [contexts.md](contexts.md) |
| Business capabilities | 47 | [capability-matrix.md](capability-matrix.md) |
| Actors | 0 | [actors.md](actors.md) |
| Domain entities | 32 | [data-model.md](data-model.md), [terms.md](terms.md) |

Pages:

- [Bounded contexts](contexts.md) — independent areas of the domain, each with its own language and rules.
- [Actors](actors.md) — who interacts with the system, and which capabilities they use.
- [Capability matrix](capability-matrix.md) — capability × bounded-context × code (modules + routes) join.
- [Glossary](terms.md) — alphabetical reference for every entity and capability name.
- [Data model](data-model.md) — narrative ER with the top-20 most central entities.
