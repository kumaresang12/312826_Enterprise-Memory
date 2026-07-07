# Module — `QATests/utils`

_Domain hint: `QA/test automation utilities`_

> ⚠️ This module summary is **degraded** — produced without a real LLM response. Treat the responsibility line as a heuristic.

## Responsibility

Provides shared test utility helpers for the QA test suite, including an API client (`apiClient.ts`) for making HTTP requests against the system under test and a file helper (`fileHelper.ts`) for file system operations such as reading/writing and cryptographic hashing via `crypto` and `fs`. Consumes configuration from `QATests/config` and is consumed by test cases like `QATests/RIAI-698` to keep test logic DRY.

## Collaborators

- `QATests/config`
- `QATests/RIAI-698`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `QATests/utils/apiClient.ts` | (no purpose returned) | — |
| `QATests/utils/fileHelper.ts` | Provides utility functions for file operations, likely including file reading, writing, and crypt… | — |

---

See also: [Modules index](index.md) — every module in this run.
