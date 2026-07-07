# Configuration — code-analyser-repo-dtzxi3xl

<!-- alpha8-narrative:overview -->
## Overview

This page documents the configuration layer that controls the application's document processing and AI capabilities. The codebase exposes 39 environment variables and 47 settings fields that tune behaviour across parsing, embedding, and classification workflows. Configuration is managed through typed settings and a small set of command-line flags built with argparse.

Key levers include `CHUNKING_STRATEGY` and `CHUNK_OVERLAP` for document segmentation, `EMBEDDING_BATCH_SIZE` and `EMBEDDING_MAX_TEXT_CHARS` for vector generation, and `CLASSIFICATION_CONTEXT` for controlling model inference. A feature flag `ENABLE_VISION_AI` gates visual processing capabilities at runtime. The environment variables follow a consistent naming scheme that maps directly to the settings schema, making it straightforward to override defaults for different deployment environments.

The tables below enumerate all detected environment variables, feature flags, and CLI options with their associated source locations. Use this reference to understand available tunables and to validate configuration when troubleshooting or adapting the system for new use cases.
<!-- /alpha8-narrative:overview -->
What this service can be configured with — env vars (typed where a settings class declares them), feature flags, and CLI arguments.

## Pages

- [Environment](./environment.md) — **39 env vars** across **3 settings class(es)**
- [Feature flags](./feature-flags.md) — **1** flag(s)
- [CLI](./cli.md) — **2** flag(s)

## What each page is for

- **Environment** is the *typed* counterpart to `operations/environments.md`: settings-class fields with type / default / required / secret flags, joined with the env-call citations and any `.env.example` documented values.
- **Feature flags** lists every flag the codebase asks about, grouped by provider (LaunchDarkly / split.io / unleash / internal / env-gated). Each row carries every call site.
- **CLI** enumerates every command-line option and argument the service exposes, grouped by the owning command.

