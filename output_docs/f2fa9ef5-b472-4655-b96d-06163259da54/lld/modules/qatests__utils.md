# Module — `QATests/utils` (LLD)

The `QATests/utils` module houses shared test utilities that keep repetitive logic out of individual test cases, exporting helpers through `apiClient.ts` and `fileHelper.ts`. It sits between `QATests/config` (which it reads for endpoint URLs and credentials) and concrete test modules like `QATests/RIAI-698`, giving it a fan-in of 1 and a fan-out of 1. One file in the module returned a degraded summary during analysis, and the public surface is currently empty—either because exports are not statically detectable or because the module relies on dynamic runtime composition patterns that obscure the interface.

This lack of a visible public surface means engineers reviewing a test failure in `QATests/RIAI-698` cannot quickly identify which utility functions are available without reading the source of `apiClient.ts` and `fileHelper.ts` directly. The degraded file further compounds discoverability, since the static analysis could not produce a purpose statement for that artifact. For a utility module serving multiple test cases, this represents a small but measurable friction point during onboarding or incident triage.

Detailed file listings and purpose statements for `apiClient.ts` and `fileHelper.ts` appear in the Codebase Guide entry for `QATests/utils`, which also notes the degraded artifact and its impact on the module's overall health score.

_Domain hint: `QA/test automation utilities`_

> ⚠️ This module summary is **degraded** — the underlying responsibility line was produced without a real LLM response. Treat it as a heuristic anchor; the tables below come from substrate.

## Responsibility

Provides shared test utility helpers for the QA test suite, including an API client (`apiClient.ts`) for making HTTP requests against the system under test and a file helper (`fileHelper.ts`) for file system operations such as reading/writing and cryptographic hashing via `crypto` and `fs`. Consumes configuration from `QATests/config` and is consumed by test cases like `QATests/RIAI-698` to keep test logic DRY.

## At a glance

| Dimension | Value |
|---|---|
| Files | 2 |
| Public surface | 0 symbol(s) |
| Collaborators | 2 |
| Fan-in | 1 module(s) |
| Fan-out | 1 module(s) |

## Depended on by

_Modules that import from this one. Edits here ripple into each of them._

- [`QATests/RIAI-698`](./qatests__riai__698.md)

## Depends on

_Modules this one imports from. These are the surfaces this module relies on._

- [`QATests/config`](./qatests__config.md)

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `QATests/utils/apiClient.ts` ⚠️ | (no purpose returned) | — |
| `QATests/utils/fileHelper.ts` | Provides utility functions for file operations, likely including file reading, writing, and crypt… | — |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/qatests__utils.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
