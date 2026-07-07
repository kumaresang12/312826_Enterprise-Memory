# Module — `deploy/k8s` (LLD)

The `deploy/k8s` directory holds Kubernetes manifests for the Enterprise Memory system's operational jobs, with a single public surface artifact: `purge-cronjob.yaml`. This CronJob resource schedules daily invocations of `src.reinvention_ai_enterprise_memory.jobs.purge_runner` to enforce TTL-based data retention policies. The module sits outside the codebase's module dependency graph—both fan-in and fan-out are zero—because it references application code only at container runtime, not through Python imports or static linkage.

From a deployment perspective, this isolation is intentional: infrastructure manifests version independently from application logic, and the CronJob consumes the purge runner as an opaque entry point. For a reader troubleshooting failed purges or adjusting the schedule, the meaningful relationship is the runtime invocation target noted above, not a compile-time dependency. The manifest itself configures cron timing, resource limits, and image tags, but the actual purge logic lives in the application module it invokes.

For file-level details—currently just the single YAML artifact—see the Codebase Guide entry for `deploy/k8s`, which enumerates all resources in this directory and their documented purposes.

_Domain hint: `Infrastructure / deployment automation for enterprise memory data retention`_

## Responsibility

Contains Kubernetes deployment manifests for the Enterprise Memory system, currently defining a scheduled `CronJob` that runs the `purge_runner` Python module daily to enforce TTL-based data retention. This module is an isolated deployment artifact with no code-level dependencies on other modules in the graph; it references the application's `jobs.purge_runner` entry point at runtime via container invocation.

## At a glance

| Dimension | Value |
|---|---|
| Files | 1 |
| Public surface | 1 symbol(s) |
| Collaborators | 1 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `purge-cronjob.yaml (CronJob resource)`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `deploy/k8s/purge-cronjob.yaml` | Defines a Kubernetes CronJob resource that schedules daily purge operations for the Enterprise Me… | `CronJob resource for purge operations` |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/deploy__k8s.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
