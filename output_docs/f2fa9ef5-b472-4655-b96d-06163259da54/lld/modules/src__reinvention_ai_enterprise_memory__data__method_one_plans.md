# Module — `src/reinvention_ai_enterprise_memory/data/method_one_plans` (LLD)

The `src/reinvention_ai_enterprise_memory/data/method_one_plans` directory operates as a leaf module with zero fan-in and zero fan-out, holding 27 JSON files that encode standardized consulting delivery methodologies. Each file—`application-managed-services.json`, `dynamics-365-erp-implementation.json`, `continuous-threat-exposure-management-ctem.json`, and twenty-four others—follows a uniform schema of sequenced steps (with `stepNumber`, `phase`, `methodGroup` fields) covering engagements from SAP implementations to generative AI delivery to cost reinvention. Because the module exposes no importable code surface and sits isolated in the dependency graph, it functions as pure static data consumed at runtime by other parts of the enterprise memory system rather than coupled through compile-time imports.

This design choice minimizes coupling: downstream consumers load and parse these JSON artifacts dynamically, avoiding a proliferation of module dependencies that would arise if each plan template were modeled as a TypeScript class or function. The trade-off is that schema validation and type safety must be enforced at the point of consumption rather than at build time, and no static analysis tool will trace which components actually read `application-migration-modernization-replatforming.json` or `data-platform-migration-rehosting.json`. The module's public surface therefore consists entirely of file names rather than exported symbols.

For a complete list of the 27 JSON plan files and their individual purposes, consult the Codebase Guide entry for `src/reinvention_ai_enterprise_memory/data/method_one_plans`.

_Domain hint: `Enterprise consulting / delivery methodology knowledge base (Method One plan templates for transformation, migration, managed services, and implementation engagements)`_

## Responsibility

Serves as a static data repository of Method One plan templates, encoded as JSON files, that describe standardized multi-phase engagement methodologies for a wide range of consulting and delivery offerings (application migration/modernization, managed services, ERP/CRM implementations such as SAP, Oracle Fusion, Salesforce, Dynamics 365, data platform work, generative AI delivery, security/identity, responsible AI, cost/productivity reinvention, transformation roadmaps, etc.). Each file exposes a uniform schema of ordered steps with `stepNumber`, `stepName`, `stepDescription`, `phase`, and `methodGroup` fields, providing reference plans that other parts of the enterprise memory system can load and reason over. The module is isolated in the dependency graph (no fan-in/fan-out), meaning it is pure data consumed at runtime rather than imported as code.

## At a glance

| Dimension | Value |
|---|---|
| Files | 27 |
| Public surface | 32 symbol(s) |
| Collaborators | 0 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `application-managed-services.json`
- `application-migration-modernization-rehosting.json`
- `application-migration-modernization-replatforming.json`
- `art-reinvention.json`
- `continuous-threat-exposure-management-ctem.json`
- `cost-productivity-reinvention.json`
- `custom-software-development-agile.json`
- `custom-software-development.json`
- `data-platform-migration-rehosting.json`
- `data-platform-migration-replatforming.json`
- `data-platform-modernization.json`
- `dynamics-365-erp-implementation.json`
- `ecommerce-implementation.json`
- `generative-ai-agent-delivery.json`
- `identity-security.json`
- `infrastructure-managed-services.json`
- `infrastructure-vulnerability-management.json`
- `journey-reinvented-operations.json`
- `manufacturing-execution-systems.json`
- `operations-managed-services.json`
- `oracle-fusion-transformation.json`
- `product-lifecycle-management-transformation.json`
- `responsible-ai.json`
- `salesforce-value-transformation-delivery.json`
- `sap-core.json`
- `transformation-strategy-integrated-roadmap.json`
- `unified-approach-managed-services.json`
- `stepNumber`
- `stepName`
- `stepDescription`
- `phase`
- `methodGroup`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/application-managed-services.json` | This JSON data file defines a structured methodology for application managed services engagements… | `stepDescription`, `stepName`, `methodGroup`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/application-migration-modernization-rehosting.json` | This file contains a structured JSON dataset defining a standardized methodology for application… | `stepDescription`, `stepName`, `methodGroup`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/application-migration-modernization-replatforming.json` | This JSON file defines a structured methodology for application migration, modernization, and rep… | `stepDescription`, `stepName`, `methodGroup`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/art-reinvention.json` | This JSON data file defines a structured methodology for ART (Agile Release Train) reinvention en… | `stepDescription`, `stepName`, `methodGroup`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/continuous-threat-exposure-management-ctem.json` | This file serves as a structured data store defining the methodology and steps for Continuous Thr… | `stepDescription`, `stepName`, `methodGroup`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/cost-productivity-reinvention.json` | This JSON data file defines a structured methodology for cost and productivity reinvention engage… | `stepDescription`, `stepName`, `methodGroup`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/custom-software-development-agile.json` | This file serves as a structured data store defining the complete Agile custom software developme… | `stepDescription`, `stepName`, `methodGroup`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/custom-software-development.json` | Stores a structured JSON dataset defining the methodology and workflow steps for custom software… | `stepDescription`, `stepName`, `methodGroup`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/data-platform-migration-rehosting.json` | This file contains a structured JSON dataset defining a step-by-step plan for migrating a data pl… | `JSON array of migration step objects` |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/data-platform-migration-replatforming.json` | This file contains a structured JSON dataset defining the complete workflow for a data platform m… | `JSON array of step objects`, `stepDescription`, `stepName`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/data-platform-modernization.json` | This file stores a structured JSON dataset defining the steps, phases, and methodology for a Data… | `data-platform-modernization.json` |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/dynamics-365-erp-implementation.json` | Defines a structured project plan for implementing Dynamics 365 ERP, containing ordered steps wit… | `dynamics-365-erp-implementation plan data` |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/ecommerce-implementation.json` | This file serves as a data resource containing a structured JSON representation of an eCommerce I… | `ecommerce-implementation.json` |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/generative-ai-agent-delivery.json` | This JSON data file defines a structured methodology for delivering a Generative AI Agent project… | `step objects with stepDescription`, `step objects with stepName`, `step objects with methodGroup`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/identity-security.json` | This file contains a structured JSON dataset defining a phased project plan for Identity Security… | — |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/infrastructure-managed-services.json` | This file serves as a static data resource containing a structured JSON array that defines the se… | `infrastructure-managed-services project plan data` |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/infrastructure-vulnerability-management.json` | This file defines a structured engagement plan for Infrastructure Vulnerability Management servic… | `assessment deliverables`, `architecture blueprint`, `requirements documentation`, … (+4) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/journey-reinvented-operations.json` | This JSON file defines a comprehensive structured plan for Journey Reinvented Operations engageme… | `periodic assessment results`, `performance outcomes`, `initiative definitions`, … (+5) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/manufacturing-execution-systems.json` | This JSON file defines a comprehensive engagement plan template for Manufacturing Execution Syste… | `engagement scope`, `MES blueprint`, `architecture design`, … (+4) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/operations-managed-services.json` | Provides a structured JSON template defining the complete lifecycle plan for Operations Managed S… | `due diligence assessment`, `transition plan`, `service management processes`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/oracle-fusion-transformation.json` | This JSON data file defines a comprehensive, multi-phase plan template for Oracle Fusion Transfor… | `oracle-fusion-transformation plan structure`, `engagement phases`, `deliverables templates`, … (+1) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/product-lifecycle-management-transformation.json` | This file defines a comprehensive Product Lifecycle Management (PLM) transformation engagement pl… | `PLM assessment`, `requirements documentation`, `architecture blueprint`, … (+4) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/responsible-ai.json` | Stores a structured JSON plan template for Responsible AI (RAI) engagements, defining assessment… | `RAI assessment results`, `architecture blueprint with RAI principles`, `transformation ambition`, … (+5) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/salesforce-value-transformation-delivery.json` | Stores a structured JSON configuration defining the phases, activities, deliverables, and outcome… | `salesforce-value-transformation-delivery` |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/sap-core.json` | This file serves as a structured data resource containing SAP Core implementation methodology. It… | `stepDescription`, `stepName`, `methodGroup`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/transformation-strategy-integrated-roadmap.json` | This file is a structured JSON dataset that defines a comprehensive transformation strategy and i… | `stepDescription`, `stepName`, `methodGroup`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/method_one_plans/unified-approach-managed-services.json` | This JSON data file defines a structured lifecycle for Unified Approach Managed Services, organiz… | `stepDescription`, `stepName`, `methodGroup`, … (+2) |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__data__method_one_plans.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
