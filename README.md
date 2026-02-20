# Welcome to the Enterprise Memory Module of ReInvention.AI Platform

Enterprise Memory is a governed enterprise knowledge management product:
- A Memory Store of versioned “memory objects” representing durable organizational knowledge (facts/decisions/summaries/snippets/templates/references).
- A Vector Retrieval Plane backed by Milvus, supporting vector search plus strict metadata + ACL filtering.
- A Prompt Library for versioned prompt assets (namespaces, immutable versions, activation pointers, policy annotations).
- A Vector Cache to reduce retrieval latency/cost and stabilize behavior under load, without bypassing policy.
- Governance + Evidence: residency fences, deletion semantics across metadata+Milvus+cache, audit event coverage, and evidence outputs for regulated customers.
It is independently marketable as:
- “Enterprise RAG foundation (governed, auditable, region-pinned)”
- “Prompt+Memory management platform”
- “Vector search + compliance evidence product”

## Repository Overview
This repository is structured to ensure seamless navigation and quick access to relevant production code. It is maintained with a focus on clarity, organization, and adherence to best practices.

### Key Features:
- **Source Code Only**: This repository is strictly for source code. Please avoid committing any artifacts.
- **Branching Strategy**: We follow a structured branching model with the following branches ([DevOps principles](https://acn-reinvention-ai.atlassian.net/wiki/spaces/RIAI/pages/51183640/DevOps+principles)):
  - `dev`: For ongoing development.
  - `release`: For preparing production-ready releases.
  - `main`: The stable branch for production.
  - Additional version-related branches may be introduced post-General Availability (GA).
- **Code Ownership**: The `CODEOWNERS` file defines the responsible individuals or teams for maintaining the repository and ensuring compliance with established rules.
- **Dynamic Application Scans**: Bruno collections are maintained in a dedicated folder to support dynamic application scanning needs.

## Development Guidelines
- Follow the [DevOps principles of the ReInvention.AI platform](DevOps principles - Reinvention_AI - Confluence).
- Keep the repository clean and organized for efficient collaboration.
- Leverage templates and actions from the following resources:
  - [Architecture Blueprints](https://github.com/Accenture-NEU/312826_architecture_blueprints)
  - [CI/CD Actions](https://github.com/Accenture-NEU/312826_ci-cd)

## Continuous Integration (CI) Pipeline
As a contributor, you are responsible for the CI pipeline. Ensure that all changes are matching the guidelines in each static branch. Inform the `neu.riai.devops` team about any newly added artifacts that require deployment pipelines into environments.

---

Thank you for contributing to the Enterprise Memory Module! Your work helps us build a reliable and scalable data management system.