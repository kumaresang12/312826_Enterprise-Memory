# Module — `src/reinvention_ai_enterprise_memory/data/arc/companions` (LLD)

The `src/reinvention_ai_enterprise_memory/data/arc/companions` module is a zero-dependency data catalog housing 147 JSON briefcase documents for Accenture's Reinvention Console, each describing a distinct asset-led journey—from `accelerate-clinical-solution.json` and `advanced-ai.json` to domain-specific transformations spanning financial services, healthcare, utilities, and cross-industry capabilities like AI, sustainability, and cybersecurity. With fan-in and fan-out both at zero, this module is a pure leaf: no code imports it, and it imports no code, functioning instead as a static knowledge corpus for retrieval workflows. One file is marked degraded, signaling incomplete or malformed companion data that may surface during enterprise memory queries.

The public surface exports twelve schema keys—`slug`, `name`, `uid`, `deep_link`, `journey_title`, `industries`, `services`, `offerings`, `experts`, `experts_deep_link`, `kx_documents`, and `last_modified`—that together define the shape of each companion document, enabling downstream systems to discover curated offerings, subject-matter experts, and linked KX assets without invoking runtime logic. Because no dependent modules register in the substrate, the catalog's consumers likely operate outside the analyzed codebase boundary, or access these files through filesystem reads or retrieval APIs rather than Python imports. The isolation simplifies versioning—new journeys drop in as additional JSON files—but the absence of a loading module means validation, deduplication, and indexing responsibilities live elsewhere.

For the complete file manifest and per-journey breakdowns, consult the Codebase Guide entry for `src/reinvention_ai_enterprise_memory/data/arc/companions`.

_Domain hint: `Enterprise consulting knowledge management — Accenture Reinvention Console asset-led journey companion catalog spanning industry and cross-industry transformation offerings`_

> ⚠️ This module summary is **degraded** — the underlying responsibility line was produced without a real LLM response. Treat it as a heuristic anchor; the tables below come from substrate.

## Responsibility

This module is a static data catalog containing JSON companion briefcase documents for Accenture's Reinvention Console (ARC), an asset-led journey system. Each file describes a distinct business/industry journey — such as `accelerate-clinical-solution`, `advanced-ai`, `cybersecurity`, `payments-transformation`, `net-zero-transition`, `enterprise-transformation-on-sap-technologies`, and ~150 others — using a consistent schema of `slug`, `name`, `uid`, `deep_link`, `last_modified`, `journey_title`, `industries`, `services`, `offerings`, `experts`, `experts_deep_link`, `kx_documents`, `asset_summary`, and `assets`. It serves as an isolated reference/knowledge base for enterprise memory retrieval, powering discovery of curated offerings, subject-matter experts, KX documents, and linked assets across industry verticals (financial services, healthcare, utilities, life sciences, retail, communications, energy, public sector, aerospace, chemicals, mining, high-tech) and horizontal capabilities (AI, sustainability, supply chain, cloud, cybersecurity, HR, marketing, commerce).

## At a glance

| Dimension | Value |
|---|---|
| Files | 147 |
| Public surface | 14 symbol(s) |
| Collaborators | 0 |
| Fan-in | 0 module(s) |
| Fan-out | 0 module(s) |

## Public surface

- `slug`
- `name`
- `uid`
- `deep_link`
- `last_modified`
- `journey_title`
- `industries`
- `services`
- `offerings`
- `experts`
- `experts_deep_link`
- `kx_documents`
- `asset_summary`
- `assets`

## Files in this module

| File | Purpose | Exports |
|---|---|---|
| `src/reinvention_ai_enterprise_memory/data/arc/companions/accelerate-clinical-solution.json` | This file defines a structured digital briefcase companion for Accelerate Clinical Solution, prov… | `Accelerate Clinical Solution` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/advanced-ai.json` | This JSON configuration file defines a 'Digital Briefcase' companion for Advanced AI topics, orga… | `Digital Briefcase`, `Advanced AI`, `Generative AI`, … (+1) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/advertising-attention-monetization.json` | Defines a structured JSON configuration for a digital briefcase companion focused on Advertising… | `advertising-attention-monetization` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/after-sales-service-reinvention.json` | This JSON data file defines the 'After-Sales Service Reinvention' asset-led journey, containing m… | `After-Sales Service Reinvention` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/ai-academy.json` | This file stores metadata and asset information for the 'AI Academy' asset-led journey. It includ… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/ai-led-insurance-transformation-for-claims.json` | Stores structured metadata for the 'AI-led Insurance Transformation for Claims' asset-led journey… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/ai-led-insurance-transformation-for-underwriting.json` | This file stores structured metadata for the 'AI-led Insurance Transformation for Underwriting' a… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/ai-powered-marketing-sales-and-service-for-communications.json` | Stores metadata and asset information for the 'AI Powered Marketing, Sales, and Service for Commu… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/application-transformation.json` | This file defines the 'Application Transformation' asset-led journey configuration, including met… | `Application Transformation` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/art-of-reinvention.json` | Stores structured metadata for the 'Art of Reinvention' asset-led journey, defining offerings, ex… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/automotive-omnichannel-experience.json` | This JSON data file stores comprehensive metadata for the 'Automotive Omnichannel Experience' ass… | `Automotive Omnichannel Experience` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/autonomous-fulfillment.json` | This file defines the complete configuration for the Autonomous Fulfillment journey, including ex… | `autonomous-fulfillment journey configuration`, `experts metadata`, `offerings metadata`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/autonomous-supply-chain.json` | Defines metadata and assets for the Autonomous Supply Chain journey, including diagnostics, data… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/b2b-customer-engagement-for-industrial.json` | This JSON file defines the complete B2B Customer Engagement for Industrial journey configuration,… | `b2b-customer-engagement-for-industrial` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/b2c-growth-for-comms.json` | This file defines a companion configuration for the 'B2C Growth for Comms' journey in the ARC sys… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/back-office-transformation-for-public-service.json` | This file defines metadata, assets, and configuration for the 'Back Office Transformation for Pub… | `back-office-transformation-for-public-service` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/brand-creative.json` | Defines configuration and metadata for the Brand & Creative companion journey in the ARC system.… | `brand-creative journey configuration` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/capital-markets-trading-technology-modernization.json` | This JSON file defines configuration metadata for a Capital Markets Trading Technology Modernizat… | `capital-markets-trading-technology-modernization` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/change-human-experience.json` | Defines configuration metadata for the Change & Human Experience journey, specifying its branding… | `change-human-experience` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/chemicals-enterprise-transformation-on-sap-technologies.json` | This JSON data file defines a comprehensive companion resource for 'Chemicals Enterprise Transfor… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/circular-economy.json` | Defines configuration data for the 'Circular Economy' companion in the ARC system. Contains metad… | `slug`, `name`, `uid`, … (+8) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/citizen-experience.json` | Defines comprehensive metadata for the 'Citizen Experience' companion, including its identificati… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/cloud-for-public-service.json` | Defines structured metadata for the 'Cloud for Public Service' companion, including associated in… | `slug`, `name`, `uid`, … (+8) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/cloud-strategy-design.json` | This file defines configuration data for the 'Cloud Strategy & Design' companion resource in the… | `slug`, `name`, `uid`, … (+9) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/commerce-execution.json` | This JSON configuration file defines the complete metadata, taxonomy, and asset catalog for the '… | `slug`, `name`, `uid`, … (+8) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/commerce-media-and-data-monetization.json` | This file is a JSON data configuration defining metadata, assets, and expertise for the 'Commerce… | `slug`, `name`, `uid`, … (+9) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/commerce-platform-design.json` | Defines a JSON configuration file for the 'Commerce Platform Design' companion, specifying metada… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/commercial-corporate-banking-transformation.json` | This file stores comprehensive metadata for the Commercial & Corporate Banking Transformation ass… | `Commercial & Corporate Banking Transformation journey metadata`, `expert profiles`, `asset references`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/comms-media-enterprise-transformation-on-sap-technologies.json` | This JSON file defines a comprehensive asset-led journey for Communications & Media enterprise tr… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/communications-network-transformation.json` | This JSON configuration file defines metadata for the Communications Network Transformation asset… | `Communications Network Transformation journey metadata`, `experts list`, `assets list`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/connect-and-optimize-operations-for-energy.json` | This JSON file defines metadata for the 'Connect and Optimize Operations for Energy' asset-led jo… | `connect-and-optimize-operations-for-energy` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/consumer-centric-supply-chain-ccsc-for-cg-s.json` | This JSON data file defines metadata for the Consumer-centric Supply Chain (CCSC) for Consumer Go… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/consumer-goods-services-enterprise-transformation-on-sap-technologies.json` | This file stores comprehensive metadata for a Consumer Goods & Services Enterprise Transformation… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/core-banking-transformation.json` | This JSON data file defines the Core Banking Transformation asset-led journey, containing metadat… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/corporate-strategy-growth.json` | Stores structured metadata defining the Corporate Strategy & Growth asset-led journey companion,… | `Corporate Strategy & Growth companion metadata` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/cost-productivity-reinvention.json` | This JSON data file defines a Cost & Productivity Reinvention briefcase containing structured met… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/critical-public-infrastructure-solutions.json` | This JSON data file defines a briefcase resource for Critical Public Infrastructure Solutions, co… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/customer-centric-supply-chain-ccsc-for-retail.json` | Defines a structured JSON configuration for the Customer-Centric Supply Chain (CCSC) for Retail b… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/customer-centric-supply-chain-ccsc.json` | Defines a comprehensive dataset for a Customer-centric Supply Chain (CCSC) briefcase containing m… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/customer-engagement-for-financial-services.json` | This file stores structured metadata for a Customer Engagement for Financial Services briefcase.… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/customer-experience-reinvention-for-energy-retail.json` | This JSON data file defines a briefcase resource for Customer Experience Reinvention in the Energ… | `customer-experience-reinvention-for-energy-retail` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/customer-growth-strategy.json` | This file defines a Customer Growth Strategy briefcase configuration containing metadata, expert… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/customer-service-reinvention.json` | Defines a structured briefcase for Customer Service Reinvention initiatives, containing metadata… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/cyber-physical-security.json` | This file defines a cyber-physical security companion configuration for Accenture's Reinvention C… | `cyber-physical-security` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/cybersecurity.json` | Defines a complete cybersecurity asset-led journey configuration for Accenture's Reinvention Cons… | `cybersecurity journey configuration` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/data-services.json` | This file defines a data services asset-led journey configuration for Accenture's Reinvention Con… | `data-services` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/design-digital-products.json` | Defines a structured asset-led journey configuration for design and digital products, including s… | `design-digital-products` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/digital-core-transformation-for-comms.json` | This file defines a comprehensive digital core transformation journey specifically for the commun… | `digital-core-transformation-for-comms` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/digital-core-transformation-for-high-tech.json` | This file defines a comprehensive digital core transformation journey specifically tailored for t… | `digital-core-transformation-for-high-tech` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/digital-core-transformation-for-media.json` | Defines a comprehensive digital core transformation journey configuration for media companies, in… | `digital-core-transformation-for-media` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/digital-engineering-and-r-d.json` | Defines a structured digital engineering and R&D asset-led journey configuration containing curat… | `digital-engineering-and-r-d` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/digital-inside-sales.json` | Provides a comprehensive JSON configuration for a Digital Inside Sales asset-led journey, includi… | `slug`, `name`, `uid`, … (+8) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/digital-lab-transformation.json` | Defines a Digital Lab Transformation asset-led journey configuration for AWS re:Invent, including… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/digital-ownership-web3-and-blockchain.json` | Defines a structured JSON configuration for the 'Digital Ownership: Web3 and Blockchain' asset-le… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/digital-production-and-operations.json` | Defines metadata and configuration for the Digital Production and Operations asset-led journey, i… | `slug`, `name`, `uid`, … (+10) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/direct-materials-supply-chain.json` | This file defines a structured JSON dataset for a Direct Materials Supply Chain asset-led journey… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/employee-experience.json` | Defines a JSON configuration file for an Employee Experience asset-led journey, containing metada… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/energy-efficiency-and-transition.json` | Defines a comprehensive JSON data structure for an Energy Efficiency and Transition asset-led jou… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/energy-enterprise-transformation-on-sap-technologies.json` | This file is a JSON data structure defining an asset-led journey for Energy Enterprise Transforma… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/energy-transition-decarbonization-solutions.json` | Defines a companion briefcase for Energy Transition & Decarbonization Solutions, containing metad… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/enterprise-performance-management.json` | This JSON file stores comprehensive metadata for the Enterprise Performance Management companion… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/enterprise-transformation-on-oracle.json` | This JSON file stores comprehensive metadata and asset information for the 'Enterprise Transforma… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/enterprise-transformation-on-sap-technologies.json` | This JSON file contains structured metadata for the 'Enterprise Transformation on SAP Technologie… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/finance-platform-transformation.json` | This file is a JSON data file containing comprehensive metadata for a Finance Platform Transforma… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/frontline-workforce-management-for-retail.json` | Stores metadata and asset information for the Frontline Workforce Management for Retail companion… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/generative-ai-greater-china.json` | This file stores structured metadata for the 'Generative AI (Greater China)' companion briefcase,… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/global-capability-center-services.json` | This file stores structured metadata for the Global Capability Center Services companion briefcas… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/go-to-market-reinvention-for-energy-b2b.json` | This JSON file contains a structured companion briefcase configuration for an Energy B2B Go-To-Ma… | `slug`, `name`, `uid`, … (+10) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/green-software-ai-cloud.json` | Provides a structured JSON dataset for a 'Green Software, AI & Cloud' companion briefcase, contai… | `slug`, `name`, `uid`, … (+10) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/grow-digital-commerce-for-consumer-goods-retail-and-travel.json` | This file defines a structured data resource (companion briefcase) for the 'Grow Digital Commerce… | `slug`, `name`, `uid`, … (+10) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/grow-digital-commerce.json` | This JSON data file defines a structured companion briefcase for the 'Grow Digital Commerce' jour… | `slug`, `name`, `uid`, … (+9) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/grow-enterprise-for-comms.json` | Defines a structured companion briefcase configuration for the 'Grow Enterprise for Comms' journe… | `slug`, `name`, `uid`, … (+10) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/grow-smb-for-comms.json` | Defines a structured companion briefcase for the 'Grow SMB for Comms' journey, containing curated… | `slug`, `name`, `uid`, … (+9) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/grow-smb-for-software-platforms.json` | Provides a structured JSON dataset for the 'Grow SMB for Software & Platforms' business journey,… | `slug`, `name`, `uid`, … (+9) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/grow-smb.json` | Defines a static JSON configuration file for a "Grow SMB" cross-industry journey companion briefc… | `slug`, `name`, `uid`, … (+9) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/health-clinical-platforms-provider.json` | Defines a catalog entry for Health Clinical Platforms (Provider) companions within Accenture's Re… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/health-digital-core-non-clinical-apps.json` | This file serves as a configuration/data catalog for the Health Digital Core (Non-clinical apps)… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/health-insurance-transformation.json` | Defines a comprehensive catalog of Health Insurance Transformation companion resources, including… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/health-provider-care-reinvention.json` | This JSON configuration file defines the Health Provider Care Reinvention companion catalog for A… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/high-tech-enterprise-transformation-on-sap-technologies.json` | Defines a comprehensive catalog of SAP technology transformation assets for high-tech enterprises… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/hr-transformation.json` | Defines metadata and asset catalog for HR Transformation companions in Accenture's Reinvention Co… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/indirect-spend-management.json` | Defines a data catalog for Indirect Spend Management companions in Accenture's Reinvention Consol… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/industrial-ai.json` | This file serves as a structured metadata catalog for Industrial AI companions within Accenture's… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/industrial-enterprise-transformation-on-sap-technologies.json` | This file serves as a static data asset containing structured metadata and a comprehensive catalo… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/infrastructure-capital-projects.json` | This JSON file defines metadata and a comprehensive catalog of assets for an infrastructure and c… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/infrastructure-engineering.json` | Defines metadata and a catalog of assets for an infrastructure engineering journey. This JSON fil… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/insurance-future-ready-technology-and-operations.json` | This file defines metadata and a comprehensive catalog of assets (podcasts, articles, tools, etc.… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/integrated-eligibility.json` | This file defines metadata and a comprehensive catalog of assets for an integrated eligibility jo… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/intelligent-asset-management.json` | This JSON file defines metadata and a catalog of assets for an intelligent asset management journ… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/intelligent-customer-service-enablement-for-public-service.json` | Defines metadata and a catalog of assets for an intelligent customer service enablement journey t… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/intelligent-finance-operations.json` | This file defines metadata and a catalog of assets for an intelligent finance operations journey… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/intelligent-marketing-performance.json` | Defines configuration metadata for the 'Intelligent Marketing Performance' journey companion, spe… | `Intelligent Marketing Performance` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/intelligent-process-for-supply-chain.json` | This JSON configuration file defines metadata for an 'Intelligent Process for Supply Chain' journ… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/intelligent-servitization-for-industrial.json` | This JSON data file defines the configuration and metadata for an 'Intelligent Servitization for… | `Intelligent Servitization for Industrial` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/intelligent-work-and-asset-management-for-utilities.json` | Defines a comprehensive data structure for the 'Intelligent Work and Asset Management for Utiliti… | `intelligent-work-and-asset-management-for-utilities` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/leadership-culture.json` | This file defines the 'Leadership & Culture' journey companion configuration, including metadata,… | `Leadership & Culture companion configuration` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/life-sciences-enterprise-transformation-on-sap-technologies.json` | This file is a structured data definition (JSON) that contains comprehensive metadata for a life… | `Life Sciences Enterprise Transformation on SAP Technologies` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/life-sciences-operations-resilience.json` | Defines a journey companion configuration for Life Sciences Operations Resilience, specifying met… | `life-sciences-operations-resilience` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/managed-services-for-applications-run-to-new.json` | This JSON data file defines a comprehensive companion guide for AWS's 'Managed Services for Appli… | `Managed Services for Applications (Run to New)` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/managed-services-for-talent-hr.json` | This JSON data file defines the 'Managed Services for Talent & HR' asset-led journey, containing… | `slug`, `name`, `uid`, … (+9) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/manufacturing-reinvention-for-chemicals.json` | Stores structured metadata about the 'Manufacturing Reinvention for Chemicals' asset-led journey,… | `slug`, `name`, `uid`, … (+9) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/manufacturing-reinvention-for-industrials.json` | Defines a JSON data file containing comprehensive metadata for the 'Manufacturing Reinvention for… | `slug`, `name`, `uid`, … (+9) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/marketing-content-activation.json` | Defines a JSON configuration file that describes the 'Marketing Content Activation' asset-led jou… | `slug`, `name`, `uid`, … (+9) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/marketing-transformation.json` | Defines a comprehensive data structure for the Marketing Transformation asset-led journey, contai… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/middle-and-back-office-transformation-for-capital-markets.json` | Defines metadata and structured content for the 'Middle and Back-Office Transformation for Capita… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/mining-enterprise-transformation-on-sap-technologies.json` | This JSON data file contains comprehensive metadata for the 'Mining Enterprise Transformation on… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/nature-biodiversity-solutions.json` | This JSON data file defines metadata for the 'Nature & Biodiversity Solutions' asset-led journey,… | `slug`, `name`, `uid`, … (+11) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/net-zero-infrastructure.json` | This file stores structured metadata for AWS's Net Zero Infrastructure journey, including expert… | `net-zero-infrastructure journey metadata`, `experts list`, `offerings list`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/net-zero-transition.json` | This JSON data file defines the Net Zero Transition journey configuration, including journey meta… | `net-zero-transition journey configuration`, `experts list`, `offerings list`, … (+1) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/network-services.json` | This file serves as a structured data resource for the Network Services journey within the ARC (A… | `Network Services journey metadata`, `experts array`, `offerings array`, … (+2) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/operating-model-and-organization-design.json` | This JSON file defines the configuration and catalog for the 'Operating Model and Organization De… | `Operating Model and Organization Design` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/operational-technology-reinvention-for-mining.json` | This file serves as a configuration/data file for the Operational Technology Reinvention for Mini… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/payments-transformation.json` | This JSON data file defines the 'Payments Transformation' companion journey, containing metadata… | `Payments Transformation companion metadata`, `experts list`, `offerings list`, … (+1) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/personalized-experiences-on-salesforce.json` | This JSON file serves as a data configuration for the 'Personalized Experiences on Salesforce' jo… | `Personalized Experiences on Salesforce journey configuration`, `asset catalog with 8 entries`, `expert information`, … (+1) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/platform-services.json` | Stores metadata and asset catalog for the Platform Services journey, defining experts, offerings,… | `Platform Services journey metadata`, `platform-services asset catalog`, `trust and safety resources` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/product-reinvention.json` | Defines a structured companion asset for the Product Reinvention journey, cataloging industries s… | `product-reinvention companion configuration` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/r-d-reinvention-for-chemicals.json` ⚠️ | (no purpose returned) | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/reimagine-banking-operations.json` | Defines a companion asset-led journey configuration for 'Reimagine Banking Operations', catalogin… | `reimagine-banking-operations` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/resilient-supply-chain-for-aerospace-defense.json` | This JSON data file defines a companion asset-led journey for 'Resilient Supply Chain for Aerospa… | `Resilient Supply Chain for Aerospace & Defense` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/resilient-supply-chain-networks.json` | Defines a companion asset-led journey for Resilient Supply Chain Networks. Catalogs industries, s… | `Resilient Supply Chain Networks` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/responsible-ai.json` | Defines a companion asset-led journey configuration for Responsible AI, providing a structured ca… | `responsible-ai companion configuration` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/retail-enterprise-transformation-on-sap-technologies.json` | This JSON file defines a structured companion asset-led journey for retail enterprise transformat… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/risk-compliance.json` | Defines a companion asset-led journey configuration for Risk & Compliance in Banking, providing m… | `risk-compliance companion configuration` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/sales-strategy-design-enablement.json` | Defines configuration data for the Sales Strategy, Design & Enablement companion journey within t… | `slug`, `name`, `uid`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/silicon-design-and-engineering-services.json` | This JSON data file defines a companion journey for Silicon Design and Engineering Services on AW… | `slug`, `name`, `uid`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/smart-connected-products-services.json` | This file is a JSON data file that defines metadata and configuration for the 'Smart Connected Pr… | `slug`, `name`, `uid`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/software-defined-vehicle.json` | Defines metadata and configuration for the Software Defined Vehicle companion journey, including… | `slug`, `name`, `uid`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/spatial-computing-extended-reality-metaverse.json` | Provides metadata and asset information for the Spatial Computing: Extended Reality & Metaverse c… | `slug`, `name`, `uid`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/supply-network-redesign-for-high-tech.json` | Defines a companion journey configuration for Supply Network Redesign in the high-tech industry.… | `slug`, `name`, `uid`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/sustainability-for-customer-brand-and-experience.json` | Provides a structured data definition for the 'Sustainability for Customer, Brand and Experience'… | `slug`, `name`, `uid`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/sustainability-for-financial-services.json` | This JSON file defines metadata, configuration, and assets for the 'Sustainability for Financial… | `slug`, `name`, `uid`, … (+3) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/sustainability-for-h-ps.json` | Defines metadata and configuration for the 'Sustainability for H&PS' (Health & Public Service) co… | `sustainability-for-h-ps` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/sustainability-measurement-analytics-performance.json` | Defines a companion journey for sustainability measurement, analytics, and performance consulting… | `sustainability-measurement-analytics-performance` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/sustainability-on-sap-technologies.json` | Defines configuration data for the 'Sustainability on SAP Technologies' companion journey, includ… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/sustainability-strategy.json` | This file defines the 'Sustainability Strategy' companion journey configuration, specifying metad… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/sustainable-value-chain.json` | Stores structured metadata for the 'Sustainable Value Chain' companion journey, defining its expe… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/talent-transformation-for-public-services.json` | Stores structured metadata for the 'Talent Transformation for Public Services' companion journey,… | — |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/talent-transformation-for-technology.json` | Defines configuration data for the 'Talent Transformation for Technology' companion journey, spec… | `talent-transformation-for-technology` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/talent-transformation.json` | This file stores comprehensive configuration data for the 'Talent Transformation' companion journ… | `talent-transformation companion journey configuration` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/technology-led-transformation.json` | Defines a companion document for Technology-led Transformation, providing a comprehensive catalog… | `technology-led-transformation`, `slug`, `name`, … (+10) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/transaction-advisory.json` | Defines a companion document for Transaction Advisory services, providing structured metadata inc… | `transaction-advisory`, `companion document structure` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/traveler-experience.json` | Defines a structured JSON document representing the 'Traveler Experience' companion within the AR… | `traveler-experience companion configuration`, `journey_title`, `industries`, … (+5) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/utilities-clean-energy-generation.json` | This file serves as a companion data document for the Utilities Clean Energy Generation domain. I… | `slug`, `name`, `uid`, … (+9) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/utilities-connected-energy-services.json` | This file serves as a structured data definition for the Utilities Connected Energy Services comp… | `slug`, `name`, `uid`, … (+10) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/utilities-enterprise-transformation-on-sap-technologies.json` | This file serves as a structured data definition for a companion document focused on Utilities En… | `JSON data structure with fields: slug, name, uid, deep_link, last_modified, journey_title, industries, services, offerings, experts, kx_documents, asset_summary, assets` |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/utilities-smart-grid-of-the-future.json` | A JSON data file defining a companion document for 'Utilities Smart Grid of the Future'. It catal… | `utilities-smart-grid-of-the-future`, `slug`, `name`, … (+10) |
| `src/reinvention_ai_enterprise_memory/data/arc/companions/workforce-transformation-for-public-service.json` | This file serves as a structured companion document for the 'Workforce Transformation for Public… | `slug`, `name`, `uid`, … (+9) |


---

**Related surfaces.** [Codebase Guide entry](../../guide/modules/src__reinvention_ai_enterprise_memory__data__arc__companions.md) · [LLD overview](../index.md) · [HLD Components](../../hld/components.md)
