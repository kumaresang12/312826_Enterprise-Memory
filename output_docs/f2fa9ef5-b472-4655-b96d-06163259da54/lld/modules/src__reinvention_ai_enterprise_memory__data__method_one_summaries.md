# Module — `src/reinvention_ai_enterprise_memory/data/method_one_summaries` (LLD)

The module `src/reinvention_ai_enterprise_memory/data/method_one_summaries` is a zero-coupling reference corpus holding 27 plain-text methodology documents—each describing a Method One standard approach for enterprise consulting delivery. Files like `application-managed-services.txt`, `continuous-threat-exposure-management-ctem.txt`, and `art-reinvention.txt` cover managed services, security frameworks, transformation methodologies, migrations, and package implementations (Dynamics 365, SAP, Salesforce). With fan-in and fan-out both zero, the module exports no code surface and depends on no collaborators; it functions purely as static data, likely consumed via file-system reads by AI components elsewhere in the package to inject domain knowledge into prompts or embeddings.

The module is marked degraded (2 of 27 files lack summaries), but the public surface enumerates all 27 text artifacts, confirming the corpus is present and stable. Readers treating this as a boundary will find no classes or functions—only a curated knowledge base for the enterprise memory system. Engineers modifying methodology content or adding new approaches will work directly with these text files; those integrating the corpus into prompt chains or retrieval-augmented generation pipelines should consult the data-loading logic in adjacent modules.

For the full file listing and per-file purposes, see the **Codebase Guide** entry for `src/reinvention_ai_enterprise_memory/data/method_one_summaries`.

_Domain hint: `Enterprise consulting delivery methodologies / knowledge base for AI-powered enterprise memory`_

> ⚠️ This module summary is **degraded** — the underlying responsibility line was produced without a real LLM response. Treat it as a heuristic anchor; the tables below come from substrate.

## Responsibility

This module is a static data/content directory containing plain-text summary documents describing Method One standard approaches and methodologies used by the Reinvention AI Enterprise Memory system. Each file documents a specific enterprise consulting delivery methodology — spanning managed services (Application, Infrastructure, Operations, Unified), migrations and modernizations (rehosting, replatforming, data platform), custom software development (fixed-scope and agile), ERP and package implementations (Dynamics 365, SAP Core, Oracle Fusion, Salesforce, eCommerce), transformation frameworks (Art of Reinvention, Cost & Productivity Reinvention, Transformation Strategy & Integrated Roadmap, Journey to Reinvented Operations), specialized domains (Generative AI Agent Delivery, Responsible AI, Identity Security, CTEM, Infrastructure Vulnerability Management, MES, PLM). The directory is isolated in the dependency graph (no code fan-in/fan-out), functioning as a reference corpus — likely consumed at runtime via file/data loading elsewhere in the package to provide methodology knowledge to AI enterprise memory features.

## At a glance

| Dimension | Value |
|---|---|
| Files | 27 |
| Public surface | 27 symbol(s) |
| Collaborators | 0 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `application-managed-services.txt`
- `application-migration-modernization-rehosting.txt`
- `application-migration-modernization-replatforming.txt`
- `art-reinvention.txt`
- `continuous-threat-exposure-management-ctem.txt`
- `cost-productivity-reinvention.txt`
- `custom-software-development-agile.txt`
- `custom-software-development.txt`
- `data-platform-migration-rehosting.txt`
- `data-platform-migration-replatforming.txt`
- `data-platform-modernization.txt`
- `dynamics-365-erp-implementation.txt`
- `ecommerce-implementation.txt`
- `generative-ai-agent-delivery.txt`
- `identity-security.txt`
- `infrastructure-managed-services.txt`
- `infrastructure-vulnerability-management.txt`
- `journey-reinvented-operations.txt`
- `manufacturing-execution-systems.txt`
- `operations-managed-services.txt`
- `oracle-fusion-transformation.txt`
- `product-lifecycle-management-transformation.txt`
- `responsible-ai.txt`
- `salesforce-value-transformation-delivery.txt`
- `sap-core.txt`
- `transformation-strategy-integrated-roadmap.txt`
- `unified-approach-managed-services.txt`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/application-managed-services.txt` | This file documents the Standard Approach for Application Managed Services (AMS), detailing the m… | `Application Managed Services methodology`, `lifecycle phases`, `operational guidance` |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/application-migration-modernization-rehosting.txt` | This file documents the standard methodology for rehosting applications during migration and mode… | `rehosting methodology`, `migration phases`, `key methods` |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/application-migration-modernization-replatforming.txt` | This file documents the Standard Approach for Application Migration & Modernization specifically… | `replatforming methodology`, `migration phases`, `key methods` |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/art-reinvention.txt` | Documents the Art of Reinvention methodology for AI-driven business transformation, detailing int… | `Art of Reinvention methodology`, `Full Art and Elements of Art deal formats`, `Digital Twin capabilities` |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/continuous-threat-exposure-management-ctem.txt` | Provides documentation and reference material describing the Continuous Threat Exposure Managemen… | `CTEM framework`, `security lifecycle phases`, `key methods` |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/cost-productivity-reinvention.txt` | Defines the Cost & Productivity Reinvention (C&PR) methodology for enterprise transformation. Thi… | `360° value generation`, `strategic alignment`, `value targeting`, … (+4) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/custom-software-development-agile.txt` | Defines the Custom Software Development Agile standard approach for building custom software usin… | `custom software solution`, `intellectual property ownership`, `product increments`, … (+5) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/custom-software-development.txt` | This file defines the Custom Software Development standard approach, which provides a structured… | `custom software solution`, `intellectual property ownership`, `requirements documentation`, … (+4) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/data-platform-migration-rehosting.txt` | Defines the Data Platform Migration Rehosting standard approach, which is a lift-and-shift strate… | `Data Platform Migration Rehosting`, `cloud-based data platform`, `migrated data components`, … (+4) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/data-platform-migration-replatforming.txt` | Defines the standard approach and methodology for migrating data platforms from on-premises or cl… | `Data Platform Migration Replatforming`, `Conduct Assessment for Data Platform Migration`, `Define Architecture Blueprint for Data Platform Migration Replatforming`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/data-platform-modernization.txt` | This file describes a comprehensive methodology for guiding clients through data platform moderni… | `modernized data platform`, `data products`, `architecture blueprint`, … (+5) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/dynamics-365-erp-implementation.txt` | This file defines the comprehensive methodology for delivering Dynamics 365 ERP implementation pr… | `D365 ERP implementation`, `configured ERP solution`, `requirements documentation`, … (+5) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/ecommerce-implementation.txt` | Provides a comprehensive methodology for eCommerce system integration projects, defining a phased… | `eCommerce solution`, `requirements documentation`, `architecture blueprint`, … (+6) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/generative-ai-agent-delivery.txt` | Defines a comprehensive standard approach for delivering Generative AI Agent solutions through st… | `Generative AI Agent Assessment`, `Design & Execute Experiment (Proof-of-Concept) for Generative AI Agent Delivery`, `Define Architecture Blueprint for Generative AI Agent Delivery`, … (+6) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/identity-security.txt` | Defines the Identity Security Standard Approach, a comprehensive framework for designing, impleme… | `identity governance model`, `access controls`, `Zero Trust implementation`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/infrastructure-managed-services.txt` | This file documents the Infrastructure Managed Services Standard Approach, detailing methodologie… | `modernized infrastructure`, `automated operations`, `cloud architecture`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/infrastructure-vulnerability-management.txt` | This file defines the Infrastructure Vulnerability Management (IVM) Standard Approach, documentin… | `Infrastructure Vulnerability Management Standard Approach`, `vulnerability remediation plans`, `compliance reports`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/journey-reinvented-operations.txt` | This file documents the Journey to Reinvented Operations Standard Approach, a comprehensive frame… | `Conduct Periodic Assessment for Operations Foundation`, `Conduct Periodic Assessment for Automated Operations`, `Conduct Periodic Assessment for Value Driven Operations`, … (+17) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/manufacturing-execution-systems.txt` | Provides comprehensive guidance for Manufacturing Execution Systems (MES) engagements, covering t… | `MES Blueprint`, `template solutions`, `plant rollout plans`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/operations-managed-services.txt` | This file documents the Operations Managed Services Standard Approach, providing a comprehensive… | `transition plans`, `service delivery operations`, `governance frameworks`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/oracle-fusion-transformation.txt` ⚠️ | (no purpose returned) | — |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/product-lifecycle-management-transformation.txt` | This file contains documentation describing the Product Lifecycle Management (PLM) Transformation… | — |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/responsible-ai.txt` | This file provides comprehensive documentation for a Responsible AI standard approach, detailing… | — |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/salesforce-value-transformation-delivery.txt` ⚠️ | (no purpose returned) | — |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/sap-core.txt` | This file contains documentation describing the SAP Core standard approach for delivering SAP tra… | — |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/transformation-strategy-integrated-roadmap.txt` | This file contains documentation describing the 'Transformation Strategy & Integrated Roadmap' me… | — |
| `src/reinvention_ai_enterprise_memory/data/method_one_summaries/unified-approach-managed-services.txt` | This file contains documentation text describing AWS's Unified Approach for Managed Services, whi… | — |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__data__method_one_summaries.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
