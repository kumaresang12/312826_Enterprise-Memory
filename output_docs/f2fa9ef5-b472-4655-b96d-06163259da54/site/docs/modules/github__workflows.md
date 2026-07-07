# Module — `.github/workflows`

_Domain hint: `CI/CD automation for the enterprise-memory service`_

## Responsibility

Defines GitHub Actions CI/CD workflow configurations for the enterprise-memory service. The active workflow (`build-enterprise-memory.yml`) delegates to a reusable Python build-and-publish workflow hosted in the shared `Accenture-NEU/312826_ci-cd` repository, while an archived `.old` variant preserves a prior Kubernetes build-and-deploy pipeline with manual environment selection. This module is isolated in the dependency graph and serves purely as build/release automation configuration rather than runtime code.

## Public surface

- `build-enterprise-memory.yml`
- `enterprise-memory.yaml.old`

## Collaborators

- `Accenture-NEU/312826_ci-cd/.github/workflows/py-build-publish.yml`
- `Accenture-NEU/312826_ci-cd/.github/workflows/py-k8s-build-deploy.yml`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `.github/workflows/build-enterprise-memory.yml` | GitHub Actions workflow configuration that orchestrates the build and publication of the enterpri… | — |
| `.github/workflows/enterprise-memory.yaml.old` | This is an archived GitHub Actions workflow configuration for building and deploying the enterpri… | — |

---

See also: [Modules index](index.md) — every module in this run.
