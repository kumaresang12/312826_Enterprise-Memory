# Module — `deploy/k8s`

_Domain hint: `Infrastructure / deployment automation for enterprise memory data retention`_

## Responsibility

Contains Kubernetes deployment manifests for the Enterprise Memory system, currently defining a scheduled `CronJob` that runs the `purge_runner` Python module daily to enforce TTL-based data retention. This module is an isolated deployment artifact with no code-level dependencies on other modules in the graph; it references the application's `jobs.purge_runner` entry point at runtime via container invocation.

## Public surface

- `purge-cronjob.yaml (CronJob resource)`

## Collaborators

- `src.reinvention_ai_enterprise_memory.jobs.purge_runner (runtime invocation target)`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `deploy/k8s/purge-cronjob.yaml` | Defines a Kubernetes CronJob resource that schedules daily purge operations for the Enterprise Me… | `CronJob resource for purge operations` |

---

See also: [Modules index](index.md) — every module in this run.
