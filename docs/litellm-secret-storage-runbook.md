# LiteLLM Tenant Secret Storage Runbook

## Purpose
This runbook explains how tenant LiteLLM secrets are handled in Enterprise Memory, how to configure local environments, and how to verify secure behavior.

The goal is to avoid storing sensitive values (like `litellm_team_key`) in plaintext database columns or Kafka payloads.

## What Changed
Tenant secrets are now handled using a secret backend abstraction:
- Backend selection is controlled by `LITELLM_SECRET_BACKEND`.
- For local development, `file` backend stores encrypted secrets in a local file.
- Database table `em_tenant_configs` stores secret references, not plaintext secrets.

Expected DB behavior after tenant creation:
- `litellm_team_id` is `NULL`
- `litellm_team_key` is `NULL`
- `litellm_team_id_secret_ref` is populated
- `litellm_team_key_secret_ref` is populated

## Command-By-Command Explanation
These commands are commonly run inside the `em_app` container:

```bash
cd /app/dev_setup
export LITELLM_SECRET_BACKEND=file
export LITELLM_SECRETS_FILE_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
export LITELLM_SECRETS_FILE_PATH=/app/dev_setup/litellm_secrets.secure.json
```

What each command does:
1. `cd /app/dev_setup`
   - Moves to the setup directory where tenant bootstrap scripts are executed.

2. `export LITELLM_SECRET_BACKEND=file`
   - Chooses the `file` secret backend for this shell session.

3. `export LITELLM_SECRETS_FILE_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"`
   - Generates a Fernet key and exports it as an environment variable.
   - This key encrypts and decrypts tenant secrets in the secure file.

4. `export LITELLM_SECRETS_FILE_PATH=/app/dev_setup/litellm_secrets.secure.json`
   - Sets where encrypted tenant secrets are stored for file backend mode.

## Why Tenant Creation Failed Before
The create script now fails fast if secure configuration is incomplete.

If `LITELLM_SECRET_BACKEND=file` and `LITELLM_SECRETS_FILE_KEY` is missing, this error is expected:

```text
LITELLM_SECRETS_FILE_KEY is required when LITELLM_SECRET_BACKEND=file
```

This prevents false success messages and avoids unsafe persistence paths.

## Local Setup (Recommended)

### 1. Add Variables to .env
Set these values in local `.env` used by Docker Compose:

```dotenv
LITELLM_SECRET_BACKEND=file
LITELLM_SECRETS_FILE_KEY=<generated-fernet-key>
LITELLM_SECRETS_FILE_PATH=/app/dev_setup/litellm_secrets.secure.json
```

Generate a Fernet key once:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Important:
- Keep this key stable across restarts.
- If you change this key later, previously encrypted secrets cannot be decrypted.

### 2. Restart App Container
After `.env` update:

```bash
docker compose up -d --force-recreate app
```

### 3. Create/Update Tenant

```bash
docker exec -it em_app bash
cd /app/dev_setup
python create_tenant.py --tenant-id emtenant1 --context sop
```

## Verification Steps

### 0. Quick Copy-Paste Flow (Host Shell)
Run from repository root on host:

```bash
# 1) Ensure app container is running
docker compose up -d app

# 2) Open shell in app container
docker exec -it em_app bash

# 3) Configure secure backend for current shell session
export LITELLM_SECRET_BACKEND=file
export LITELLM_SECRETS_FILE_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
export LITELLM_SECRETS_FILE_PATH=/app/dev_setup/litellm_secrets.secure.json

# 4) Create tenant (this writes encrypted secrets)
cd /app/dev_setup
python create_tenant.py --tenant-id emtenant1 --context sop

# 5) Verify file exists at configured location
ls -l /app/dev_setup/litellm_secrets.secure.json

# 6) If not found, locate it anywhere under /app
find /app -name "litellm_secrets.secure.json" 2>/dev/null
```

### 1. Check Tenant Row

```bash
docker exec -it em_postgres psql -U postgres -d enterprise_memory -c "select tenant_id, classification_context, litellm_team_id, litellm_team_key, litellm_team_id_secret_ref, litellm_team_key_secret_ref from public.em_tenant_configs;"
```

Expected:
- Row exists for tenant/context.
- Plaintext columns are null.
- Secret reference columns are populated.

### 2. Check Encrypted Secret File Exists
Inside `em_app`:

```bash
ls -l /app/dev_setup/litellm_secrets.secure.json
```

Expected:
- File exists.
- Contains encrypted payload data (not plaintext team key).

### 3. Confirm Runtime Environment Values
Inside `em_app`:

```bash
echo "LITELLM_SECRET_BACKEND=$LITELLM_SECRET_BACKEND"
echo "LITELLM_SECRETS_FILE_PATH=$LITELLM_SECRETS_FILE_PATH"
test -n "$LITELLM_SECRETS_FILE_KEY" && echo "LITELLM_SECRETS_FILE_KEY is set" || echo "LITELLM_SECRETS_FILE_KEY is missing"
```

Expected:
- Backend is `file` (unless intentionally using `aws`).
- File path points to the expected location.
- Key is set.

## Troubleshooting

### Error: Missing `LITELLM_SECRETS_FILE_KEY`
Cause:
- File backend selected but key not set.

Fix:
- Set `LITELLM_SECRETS_FILE_KEY` in shell or `.env`.
- Recreate `app` container so env changes apply.

### Error: Tenant command says success but no row in DB
Cause:
- Older script behavior may have ignored internal repository failure.

Fix:
- Use latest script with fail-fast behavior.
- Review `tenant_config_repository` logs for root exception.

### Error: Decryption failures after restart
Cause:
- Fernet key changed.

Fix:
- Restore original `LITELLM_SECRETS_FILE_KEY` used to encrypt existing values.
- Recreate tenants only if key recovery is impossible.

### File backend data lost after container reset
Cause:
- Secure file path not on a persistent volume.

Fix:
- Mount persistent volume for `LITELLM_SECRETS_FILE_PATH`, or
- Move to AWS Secrets Manager backend for durable secret storage.

### Why I can see .example but not .json
Cause:
- `litellm_secrets.secure.json.example` is a committed template file.
- `litellm_secrets.secure.json` is generated only at runtime when a tenant secret is persisted.
- The real file is git-ignored and may live only inside container filesystem.

Fix/Check:
- Do not use `docker cp dev_setup/ ...` as proof that runtime secret file exists.
- Run tenant creation first, then check configured path and run `find /app -name "litellm_secrets.secure.json"`.

## Security Guidance
- Never commit real `.env` to source control.
- Never log secret values in plaintext.
- Rotate `LITELLM_SECRETS_FILE_KEY` only with a planned re-encryption/migration process.
- Prefer cloud secret manager backends in non-local environments.

## Optional: AWS Backend (Non-Local)
For shared or production-like environments, set:

```dotenv
LITELLM_SECRET_BACKEND=aws
```

Then ensure IAM permissions for Secrets Manager access are configured for the runtime identity.

## DevOps Action Plan (Non-Local)

### Scope and Ownership
Platform/DevOps team responsibilities:
- Provision AWS Secrets Manager access pattern for application workloads.
- Provision IAM role and policy with least privilege.
- Configure KMS key usage for Secrets Manager encryption.
- Inject runtime env vars in deployment manifests/pipeline.
- Enable CloudTrail/monitoring and rotation controls.

Application team responsibilities:
- Provide secret naming convention and expected secret read/write operations.
- Validate end-to-end create/read flows in each environment.
- Confirm no plaintext secrets in DB columns or logs.

### Required Runtime Variables
Set these in non-local environments:

```dotenv
LITELLM_SECRET_BACKEND=aws
AWS_REGION=us-east-1
```

Do not set local file variables in non-local environments:
- `LITELLM_SECRETS_FILE_KEY`
- `LITELLM_SECRETS_FILE_PATH`

### Secret Naming Convention
Recommended pattern:

```text
/<org>/<app>/<env>/litellm/<tenant_id>/<classification_context>/<secret_name>
```

Example:

```text
/neu/enterprise-memory/dev/litellm/emtenant1/sop/team_key
```

### IAM Policy (Least Privilege)
Attach policy to the application runtime role (example values; replace placeholders):

```json
{
   "Version": "2012-10-17",
   "Statement": [
      {
         "Sid": "SecretsManagerAccess",
         "Effect": "Allow",
         "Action": [
            "secretsmanager:CreateSecret",
            "secretsmanager:DescribeSecret",
            "secretsmanager:GetSecretValue",
            "secretsmanager:PutSecretValue"
         ],
         "Resource": [
            "arn:aws:secretsmanager:us-east-1:123456789012:secret:/neu/enterprise-memory/*"
         ]
      },
      {
         "Sid": "KmsForSecretsManager",
         "Effect": "Allow",
         "Action": [
            "kms:Decrypt",
            "kms:Encrypt",
            "kms:GenerateDataKey"
         ],
         "Resource": [
            "arn:aws:kms:us-east-1:123456789012:key/00000000-0000-0000-0000-000000000000"
         ]
      }
   ]
}
```

### Kubernetes/EKS Deployment Wiring
Inject env vars in workload spec for app container:

```yaml
env:
   - name: LITELLM_SECRET_BACKEND
      value: aws
   - name: AWS_REGION
      value: us-east-1
```

Use workload identity (IRSA or equivalent) so pods assume IAM role without static AWS keys.

### Executable DevOps Validation Commands
Run from operator shell with AWS CLI configured:

```bash
# 1) Confirm caller identity
aws sts get-caller-identity

# 2) Verify role can create a test secret
aws secretsmanager create-secret \
   --name "/neu/enterprise-memory/dev/litellm/smoke/test_key" \
   --secret-string "smoke-value"

# 3) Verify role can read the secret
aws secretsmanager get-secret-value \
   --secret-id "/neu/enterprise-memory/dev/litellm/smoke/test_key"

# 4) Verify role can rotate/update value
aws secretsmanager put-secret-value \
   --secret-id "/neu/enterprise-memory/dev/litellm/smoke/test_key" \
   --secret-string "smoke-value-v2"

# 5) Cleanup smoke secret
aws secretsmanager delete-secret \
   --secret-id "/neu/enterprise-memory/dev/litellm/smoke/test_key" \
   --force-delete-without-recovery
```

Run app-level smoke validation after deployment:

```bash
# Create tenant using deployed app process
python dev_setup/create_tenant.py --tenant-id emtenant1 --context sop

# Verify DB stores refs, not plaintext
psql "$DATABASE_URL" -c "select tenant_id, classification_context, litellm_team_id, litellm_team_key, litellm_team_id_secret_ref, litellm_team_key_secret_ref from public.em_tenant_configs where tenant_id='emtenant1' and classification_context='sop';"
```

Expected:
- `litellm_team_id` is null
- `litellm_team_key` is null
- ref columns are populated

### CI/CD Pipeline Updates
- Add environment-specific vars in deployment stage: `LITELLM_SECRET_BACKEND=aws`, `AWS_REGION`.
- Validate IAM role binding in pre-deploy check.
- Add post-deploy smoke test for tenant create/read path.
- Block promotion if smoke test fails.

### Monitoring and Audit
- Enable CloudTrail events for Secrets Manager and KMS.
- Alert on access denied for Secrets Manager operations.
- Alert on repeated decryption failures or missing secret references.
- Retain audit logs per compliance policy.

### Rotation and Recovery
- Use controlled rotation window for team keys.
- Keep backward-compatible read path during rotation window.
- Document break-glass recovery process for revoked IAM/KMS access.

### Rollout and Rollback Strategy
Rollout:
1. Deploy to lower environment with `LITELLM_SECRET_BACKEND=aws`.
2. Run smoke tests and verify DB reference-only behavior.
3. Promote to next environments after sign-off.

Rollback:
1. Revert deployment to last known good release.
2. Keep secret references intact; do not repopulate plaintext columns.
3. Fix IAM/KMS/deployment wiring, then re-run smoke tests.

### DevOps Ready Checklist
1. IAM policy attached and validated.
2. KMS access validated for runtime role.
3. Runtime env vars injected by deployment.
4. No static AWS credentials in app env.
5. Post-deploy smoke test automated.
6. CloudTrail and alerts enabled.
7. Runbook handed over to on-call.

## Related Files
- `dev_setup/create_tenant.py`
- `src/reinvention_ai_enterprise_memory/utils/litellm_secret_store.py`
- `src/reinvention_ai_enterprise_memory/repositories/tenant_config_repository.py`
- `.env.example`

## Quick Team Checklist
1. Set backend and key env vars.
2. Restart `em_app` container.
3. Run tenant setup script.
4. Verify DB has secret refs, not plaintext.
5. Verify encrypted file exists and is protected.
