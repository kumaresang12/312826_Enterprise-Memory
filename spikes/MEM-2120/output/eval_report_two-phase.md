# MEM-2544 Solution Retrieval Evaluation — two-phase

Generated: 2026-03-27 10:01 UTC

## Single-Match (25 queries)

### Phase 1 (Vector Retrieval)
- Recall@1: 16/25 (64.0%)
- Recall@3: 22/25 (88.0%)
- Recall@5: 22/25 (88.0%)
- MRR: 0.770

### Phase 3 (LLM Selection)
- LLM Accuracy: 21/25 (84.0%)
- Candidate Presence Rate: 22/25 (88.0%)
- LLM Accuracy (when present): 95.5%

### Per-Query Details

| Query | SA | Expected | Result | Rank |
|-------|-----|----------|--------|------|
| + We need to transform our SAP ERP systems for our e... | sap-core | energy-enterprise-transformation-on-sap-technologies | energy-enterprise-transformation-on-sap-technologies | 1 |
| + We're implementing SAP S/4HANA for our utilities a... | sap-core | utilities-enterprise-transformation-on-sap-technologies | utilities-enterprise-transformation-on-sap-technologies | 2 |
| + We need SAP transformation for our mining and natu... | sap-core | mining-enterprise-transformation-on-sap-technologies | mining-enterprise-transformation-on-sap-technologies | 1 |
| - Our retail business needs to implement SAP S/4HANA... | sap-core | retail-enterprise-transformation-on-sap-technologies | consumer-goods-services-enterprise-transformation-on-sap-technologies | 7 |
| + We need SAP ERP implementation for our chemicals m... | sap-core | chemicals-enterprise-transformation-on-sap-technologies | chemicals-enterprise-transformation-on-sap-technologies | 1 |
| - We need to reduce costs and improve operational pr... | cost-productivity-reinvention | cost-productivity-reinvention | indirect-spend-management | 10 |
| + We need to optimize our retail frontline workforce... | art-reinvention | frontline-workforce-management-for-retail | frontline-workforce-management-for-retail | 1 |
| + We need autonomous fulfillment capabilities for ou... | journey-reinvented-operations | autonomous-fulfillment | autonomous-fulfillment | 1 |
| + We want to optimize our indirect procurement spend... | cost-productivity-reinvention | indirect-spend-management | indirect-spend-management | 1 |
| + We need to establish a modern data foundation and ... | data-platform-modernization | data-services | data-services | 1 |
| - We need to scale generative AI adoption across our... | generative-ai-agent-delivery | advanced-ai | (none) | 6 |
| + We need to accelerate our clinical trials and impr... | art-reinvention | accelerate-clinical-solution | accelerate-clinical-solution | 2 |
| + We want to transform our banking operations with i... | journey-reinvented-operations | reimagine-banking-operations | reimagine-banking-operations | 2 |
| + We need to transform our insurance underwriting wi... | journey-reinvented-operations | ai-led-insurance-transformation-for-underwriting | ai-led-insurance-transformation-for-underwriting | 1 |
| - We need a comprehensive talent transformation prog... | art-reinvention | talent-transformation | art-of-reinvention | 3 |
| + We're implementing Oracle Fusion Cloud ERP for our... | oracle-fusion-transformation | enterprise-transformation-on-oracle | enterprise-transformation-on-oracle | 2 |
| + We need to strengthen our cybersecurity posture an... | continuous-threat-exposure-management-ctem | cybersecurity | cybersecurity | 1 |
| + We want to modernize our legacy applications and m... | application-migration-modernization-replatforming | application-transformation | application-transformation | 1 |
| + We need to transform our HR processes and implemen... | art-reinvention | hr-transformation | hr-transformation | 1 |
| + We need to modernize our payments infrastructure f... | journey-reinvented-operations | payments-transformation | payments-transformation | 2 |
| + We want to develop a comprehensive sustainability ... | transformation-strategy-integrated-roadmap | sustainability-strategy | sustainability-strategy | 1 |
| + We need to implement responsible AI governance and... | responsible-ai | responsible-ai | responsible-ai | 1 |
| + Our life sciences company needs SAP S/4HANA for ph... | sap-core | life-sciences-enterprise-transformation-on-sap-technologies | life-sciences-enterprise-transformation-on-sap-technologies | 1 |
| + We want to grow our digital commerce and e-commerc... | ecommerce-implementation | grow-digital-commerce-for-consumer-goods-retail-and-travel | grow-digital-commerce-for-consumer-goods-retail-and-travel | 1 |
| + We want to create personalized customer experience... | salesforce-value-transformation-delivery | personalized-experiences-on-salesforce | personalized-experiences-on-salesforce | 1 |

## Ambiguous (7 queries)

- Coverage@5: 57.1%
- Any Hit Rate: 85.7%
- LLM Hit Rate: 57.1%

## No-Match (5 queries)

- LLM Rejection Rate: 100.0%
- Max similarities: ['60.0', '93.3', '75.5', '60.0', '60.0']