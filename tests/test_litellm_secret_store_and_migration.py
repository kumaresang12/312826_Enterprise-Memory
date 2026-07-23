import json
from cryptography.fernet import Fernet
import pytest

from src.reinvention_ai_enterprise_memory.repositories.tenant_config_repository import (
    TenantConfigRepository,
)
from src.reinvention_ai_enterprise_memory.utils.litellm_secret_store import LiteLLMSecretStore


class _FakeSecretStore:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def set_secret(self, secret_ref: str, secret_value: str) -> None:
        self.calls.append((secret_ref, secret_value))


class _FakeDB:
    def __init__(self) -> None:
        self.commit_calls = 0
        self.rollback_calls = 0

    def commit(self) -> None:
        self.commit_calls += 1

    def rollback(self) -> None:
        self.rollback_calls += 1


class _TenantRecord:
    def __init__(self) -> None:
        self.tenant_id = "emtenant1"
        self.classification_context = "sop"
        self.litellm_api_key_secret_ref = "em/emtenant1/sop/litellm_api_key"
        self.litellm_team_id_secret_ref = "em/emtenant1/sop/litellm_team_id"
        self.litellm_team_key_secret_ref = "em/emtenant1/sop/litellm_team_key"
        self.litellm_api_key = "legacy-api-key"
        self.litellm_team_id = "legacy-team-id"
        self.litellm_team_key = "legacy-team-key"


def test_file_backend_round_trip_encrypts_and_decrypts(monkeypatch: pytest.MonkeyPatch, tmp_path):
    secrets_path = tmp_path / "litellm_secrets.secure.json"
    key = Fernet.generate_key().decode("utf-8")

    monkeypatch.setenv("LITELLM_SECRET_BACKEND", "file")
    monkeypatch.setenv("LITELLM_SECRETS_FILE_KEY", key)
    monkeypatch.setenv("LITELLM_SECRETS_FILE_PATH", str(secrets_path))

    store = LiteLLMSecretStore()
    store.set_secret("em/emtenant1/sop/litellm_team_key", "super-secret-value")

    assert store.get_secret("em/emtenant1/sop/litellm_team_key") == "super-secret-value"
    assert secrets_path.exists()

    payload = json.loads(secrets_path.read_text(encoding="utf-8"))
    assert "super-secret-value" not in json.dumps(payload)


def test_file_backend_missing_key_raises_runtime_error(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setenv("LITELLM_SECRET_BACKEND", "file")
    monkeypatch.delenv("LITELLM_SECRETS_FILE_KEY", raising=False)
    monkeypatch.setenv("LITELLM_SECRETS_FILE_PATH", str(tmp_path / "secrets.json"))

    store = LiteLLMSecretStore()

    with pytest.raises(RuntimeError, match="LITELLM_SECRETS_FILE_KEY is required"):
        store.set_secret("em/emtenant1/sop/litellm_team_key", "value")


def test_file_backend_invalid_key_raises_value_error(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setenv("LITELLM_SECRET_BACKEND", "file")
    monkeypatch.setenv("LITELLM_SECRETS_FILE_KEY", "not-a-valid-fernet-key")
    monkeypatch.setenv("LITELLM_SECRETS_FILE_PATH", str(tmp_path / "secrets.json"))

    store = LiteLLMSecretStore()

    with pytest.raises(ValueError):
        store.set_secret("em/emtenant1/sop/litellm_team_key", "value")


def test_migration_clears_plaintext_even_when_secret_refs_exist():
    repo = TenantConfigRepository.__new__(TenantConfigRepository)
    repo.db = _FakeDB()
    repo.secret_store = _FakeSecretStore()

    tenant_record = _TenantRecord()

    api_ref, team_id_ref, team_ref = repo._migrate_plaintext_secrets_if_needed(tenant_record)

    assert api_ref == tenant_record.litellm_api_key_secret_ref
    assert team_id_ref == tenant_record.litellm_team_id_secret_ref
    assert team_ref == tenant_record.litellm_team_key_secret_ref

    assert tenant_record.litellm_api_key is None
    assert tenant_record.litellm_team_id is None
    assert tenant_record.litellm_team_key is None

    assert repo.secret_store.calls == [
        ("em/emtenant1/sop/litellm_api_key", "legacy-api-key"),
        ("em/emtenant1/sop/litellm_team_key", "legacy-team-key"),
        ("em/emtenant1/sop/litellm_team_id", "legacy-team-id"),
    ]
    assert repo.db.commit_calls == 1
    assert repo.db.rollback_calls == 0
