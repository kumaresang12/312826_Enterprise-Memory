# Module — `.github/workflows` (LLD)

The `.github/workflows` directory holds two workflow definition files that govern the build and release lifecycle of the enterprise-memory service. The active pipeline, `build-enterprise-memory.yml`, delegates to reusable actions maintained in `Accenture-NEU/312826_ci-cd`—specifically `py-build-publish.yml` for Python packaging and artifact publication—reflecting a deliberate choice to centralize CI/CD logic across the organization rather than inline it into each repository. The older `enterprise-memory.yaml.old` file retains a manual-approval Kubernetes deployment workflow (`py-k8s-build-deploy.yml`) that has since been superseded, preserved for rollback reference or historical audit.

This module exhibits zero fan-in and zero fan-out because workflows are configuration artifacts consumed by the GitHub Actions runtime, not imported by other modules at build or run time. Neither dependent nor dependency modules appear in the graph, underscoring that these files orchestrate external tooling rather than participate in the internal architecture. The isolation means changes here ripple only to release engineers and deployment pipelines, not to developers working in `src` or `tests`.

For the complete file listing and line-level annotations of both workflow definitions, consult the **Codebase Guide** entry for `.github/workflows`.

_Domain hint: `CI/CD automation for the enterprise-memory service`_

## Responsibility

Defines GitHub Actions CI/CD workflow configurations for the enterprise-memory service. The active workflow (`build-enterprise-memory.yml`) delegates to a reusable Python build-and-publish workflow hosted in the shared `Accenture-NEU/312826_ci-cd` repository, while an archived `.old` variant preserves a prior Kubernetes build-and-deploy pipeline with manual environment selection. This module is isolated in the dependency graph and serves purely as build/release automation configuration rather than runtime code.

## At a glance

| Dimension | Value |
|---|---|
| Files | 2 |
| Public surface | 2 symbol(s) |
| Collaborators | 2 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `build-enterprise-memory.yml`
- `enterprise-memory.yaml.old`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `.github/workflows/build-enterprise-memory.yml` | GitHub Actions workflow configuration that orchestrates the build and publication of the enterpri… | — |
| `.github/workflows/enterprise-memory.yaml.old` | This is an archived GitHub Actions workflow configuration for building and deploying the enterpri… | — |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/github__workflows.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
