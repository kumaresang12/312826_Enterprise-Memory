# LiteLLM Tenant Secret Storage Runbook

## Purpose
This runbook explains the current secret strategy:
- Local/dev: store tenant LiteLLM credentials in `.env`
- Non-local/prod: store tenant LiteLLM credentials in AWS SSM Parameter Store

The database stores `NULL` for sensitive fields (`litellm_team_key`, `litellm_team_id`, `litellm_api_key`) and credentials are resolved at runtime from the configured backend.

## Architecture Summary
- `LITELLM_SECRET_BACKEND=env` uses encrypted `.env` values.
- `LITELLM_SECRET_BACKEND=env` uses `.env` values.
- `LITELLM_SECRET_BACKEND=ssm` uses AWS SSM Parameter Store SecureString values.
- Secret names are deterministic and generated from templates:
  - `LITELLM_API_KEY_REF_TEMPLATE`
  - `LITELLM_TEAM_ID_REF_TEMPLATE`
  - `LITELLM_TEAM_KEY_REF_TEMPLATE`

Recommended team key template:
- `/riai/litellm/keys/key-{tenant_id}`

## End-to-End Lifecycle
### 1. Tenant Create/Update
1. `create_tenant.py` gets `team_id` and `team_key` from LiteLLM proxy.
2. Repository builds secret names from templates.
3. Repository writes credentials to configured backend:
   - local: encrypted into `.env`
   - non-local: `PutParameter` to SSM
4. DB row is written with sensitive credential columns set to `NULL`.

### 2. Runtime Read
1. Service requests tenant config.
2. Repository reads DB row.
3. Repository resolves credentials using deterministic secret name + backend.
4. Resolved values are returned in-memory to the caller.

### 3. Legacy Plaintext Migration
1. If plaintext credentials still exist in DB, repository pushes them to backend.
2. Repository clears plaintext DB columns.
3. Migration commit failures are logged as warnings and read flow continues.

## Local Setup (.env Backend)
Set in local `.env`:

```dotenv
LITELLM_SECRET_BACKEND=env
LITELLM_ENV_FILE_PATH=.env
LITELLM_ENV_VAR_PREFIX=LITELLM_SECRET
LITELLM_API_KEY_REF_TEMPLATE=litellm_api_key_{tenant_id}_{classification_context}
LITELLM_TEAM_ID_REF_TEMPLATE=litellm_team_id_{tenant_id}_{classification_context}
LITELLM_TEAM_KEY_REF_TEMPLATE=/riai/litellm/keys/key-{tenant_id}
```

Run tenant setup:

```bash
docker exec -it em_app bash
cd /app/dev_setup
python create_tenant.py --tenant-id emtenant1 --context sop
```

Verify env value was written:

```bash
grep "LITELLM_SECRET_" /app/.env
```

## Non-Local/Production Setup (AWS SSM Parameter Store)
Set environment variables in deployment:

```dotenv
LITELLM_SECRET_BACKEND=ssm
AWS_REGION=us-east-1
LITELLM_TEAM_KEY_REF_TEMPLATE=/riai/litellm/keys/key-{tenant_id}
LITELLM_TEAM_ID_REF_TEMPLATE=/riai/litellm/team-id/{tenant_id}
LITELLM_API_KEY_REF_TEMPLATE=/riai/litellm/api-key/{tenant_id}/{classification_context}
```

Notes:
- `LITELLM_TEAM_KEY_REF_TEMPLATE` is aligned to your existing parameter path convention shown in AWS screenshots.
- In each environment account (dev01/test01/prod), the same parameter path can be used and values are environment-specific by account.

Optional fixed tenant-key overrides (if DevOps injects direct values):
- `LITELLLM_TEAM_KEY1` for `emtenant1`
- `LITELLLM_TEAM_KEY2` for `emtenant2`

The app now supports these variables directly at runtime for compatibility with existing deployments.

## SSM IAM Requirements
Runtime role needs at minimum:
- `ssm:GetParameter`
- `ssm:PutParameter`
- `kms:Decrypt`
- `kms:Encrypt`
- `kms:GenerateDataKey`

Scope IAM resources to expected parameter prefixes, for example:
- `/riai/litellm/keys/*`

## Validation Checklist
1. Create/update a tenant successfully.
2. Confirm DB row has `litellm_team_key=NULL` (and optionally other sensitive fields null).
3. Confirm resolved runtime calls still work (embedding/retrieval).
4. For local backend, confirm variables exist in `.env`.
4. For local backend, confirm variables exist in `.env`.
5. For SSM backend, confirm parameter exists and value can be retrieved with decryption.

## Useful Commands
Check DB:

```bash
docker exec -it em_postgres psql -U postgres -d enterprise_memory -c "select tenant_id, classification_context, litellm_team_id, litellm_team_key, litellm_api_key from public.em_tenant_configs;"
```

Check SSM parameter value:

```bash
aws ssm get-parameter --name "/riai/litellm/keys/key-emtenant1" --with-decryption --region us-east-1
```

Write SSM parameter value:

```bash
aws ssm put-parameter --name "/riai/litellm/keys/key-emtenant1" --type SecureString --value "<team-key>" --overwrite --region us-east-1
```

## Security Notes
- Never log secret values.
- Never commit real `.env`.
- Keep IAM permissions least-privilege.
- Use IRSA/workload identity in Kubernetes; avoid static AWS access keys.

## Related Files
- `src/reinvention_ai_enterprise_memory/utils/litellm_secret_store.py`
- `src/reinvention_ai_enterprise_memory/repositories/tenant_config_repository.py`
- `dev_setup/create_tenant.py`
- `.env.example`
