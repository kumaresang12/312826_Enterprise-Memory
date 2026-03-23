# MEM-2550 Spike - Centralized Guardrails with Microsoft Presidio

This spike demonstrates a **bidirectional Guardrails module** (pre-LLM + post-LLM) using **Microsoft Presidio running only in Docker containers**.

## What this spike covers

- Pre-guard PII detection before LLM call
- Post-guard PII detection on LLM output
- Configurable action per entity: `ANONYMIZE`, `REPLACE`, `MASK_PARTIAL`, `REDACT`, `ENCRYPT`, `WARN`, `BLOCK`
- Block mode for critical entities (`US_SSN`, `CREDIT_CARD`, `PASSPORT`)
- Structured/semi-structured support for JSON and CSV/DataFrame-like flows
- Structured/semi-structured support for JSON and CSV/DataFrame-like flows (blocked values are replaced with `<BLOCKED:ENTITY_TYPE>` so processing/reporting can continue)
- Custom recognizers (regex): `EMPLOYEE_ID`, `CONTRACT_NUMBER`, `PROPRIETARY_CODE`, `PASSPORT`
- Audit-safe logging (no raw PII logged; only entity type, score, action, timestamp, position)
- Multi-language ready config (`DEFAULT_LANGUAGE`, default `en`)

## Identification entity catalog

The spike identification is aligned to this entity set:

- `CREDIT_CARD`
- `CRYPTO`
- `DATE_TIME`
- `EMAIL_ADDRESS`
- `IBAN_CODE`
- `IP_ADDRESS`
- `MAC_ADDRESS`
- `NRP` (custom logic + context)
- `LOCATION`
- `PERSON`
- `PHONE_NUMBER`
- `MEDICAL_LICENSE`
- `URL`

Additional enterprise-specific entities retained in this spike:

- `EMPLOYEE_ID`
- `PASSPORT`
- `US_SSN`
- `CONTRACT_NUMBER`
- `PROPRIETARY_CODE`

## Single entrypoint (Docker Compose only)

From this folder:

```powershell
docker compose up --build --abort-on-container-exit
```

Or with Podman Compose:

```powershell
podman compose up --build --abort-on-container-exit
```

That is the only entrypoint for running the spike.

## Saved output file

- The spike writes a readable report with tables to `./output/guardrails_spike_report.md`.
- This file is mounted from container path `/app/output/guardrails_spike_report.md`.
- The report contains summary, entity-action mapping, entity-wise bidirectional demo results (one sentence/test per entity), a separate per-entity-action bidirectional table, structured data results, audit events, and incidents.
- You can open it after `podman compose up` finishes.

## Services

- `presidio-analyzer` (Microsoft Presidio Analyzer container)
- `presidio-anonymizer` (Microsoft Presidio Anonymizer container)
- `guardrails-spike` (this spike app)

## Configuration

Configured via environment variables in `docker-compose.yml`:

- `PRESIDIO_ANALYZER_URL`
- `PRESIDIO_ANONYMIZER_URL`
- `DEFAULT_LANGUAGE`
- `BLOCK_MODE`
- `FLOW_NAME`
- `ENTITY_ACTIONS_JSON`

## Notes

- This is a spike, so the LLM call is mocked (`fake_llm_response`) to show pre/post guard behavior in one run.
- Output includes demonstration logs/events and sanitized payloads.
