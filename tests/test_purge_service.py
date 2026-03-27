from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo
from unittest.mock import MagicMock, patch

from src.reinvention_ai_enterprise_memory.services.purge_service import (
    PurgeSettings,
    PurgeService,
    compute_project_cutoff_utc_naive,
)


def test_purge_timezone_default_is_ist(monkeypatch):
    monkeypatch.delenv("PURGE_TIMEZONE", raising=False)
    monkeypatch.delenv("RAG_LATEST_TTL_DAYS_DEFAULT", raising=False)
    monkeypatch.delenv("RAG_NON_LATEST_TTL_DAYS_DEFAULT", raising=False)
    monkeypatch.delenv("PROJECT_INIT_TTL_MINUTES_DEFAULT", raising=False)
    monkeypatch.delenv("RAG_LATEST_TTL_MINUTES_DEFAULT", raising=False)
    monkeypatch.delenv("RAG_NON_LATEST_TTL_MINUTES_DEFAULT", raising=False)
    config = PurgeSettings.from_env()
    assert config.timezone_name == "Asia/Kolkata"
    assert config.rag_latest_ttl_days == 180
    assert config.rag_non_latest_ttl_days == 90


def test_purge_timezone_can_be_overridden_to_gmt(monkeypatch):
    monkeypatch.setenv("PURGE_TIMEZONE", "Etc/GMT")
    monkeypatch.setenv("RAG_LATEST_TTL_DAYS_DEFAULT", "365")
    monkeypatch.setenv("RAG_NON_LATEST_TTL_DAYS_DEFAULT", "120")
    config = PurgeSettings.from_env()
    assert config.timezone_name == "Etc/GMT"
    assert config.rag_latest_ttl_days == 365
    assert config.rag_non_latest_ttl_days == 120


def test_compute_project_cutoff_uses_timezone_correctly():
    now_ist = datetime(2026, 3, 23, 5, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
    cutoff = compute_project_cutoff_utc_naive(now_ist, ttl_days=90)
    assert cutoff == datetime(2025, 12, 23, 0, 0)


def test_ttl_minutes_override_days_for_local_testing(monkeypatch):
    monkeypatch.setenv("PROJECT_INIT_TTL_DAYS_DEFAULT", "90")
    monkeypatch.setenv("RAG_LATEST_TTL_DAYS_DEFAULT", "180")
    monkeypatch.setenv("RAG_NON_LATEST_TTL_DAYS_DEFAULT", "90")

    monkeypatch.setenv("PROJECT_INIT_TTL_MINUTES_DEFAULT", "2")
    monkeypatch.setenv("RAG_LATEST_TTL_MINUTES_DEFAULT", "5")
    monkeypatch.setenv("RAG_NON_LATEST_TTL_MINUTES_DEFAULT", "2")

    config = PurgeSettings.from_env()

    assert config.project_init_ttl_days == 2 / 1440
    assert config.rag_latest_ttl_days == 5 / 1440
    assert config.rag_non_latest_ttl_days == 2 / 1440


def test_project_purge_dry_run_skips_delete_and_db_update():
    config = PurgeSettings(
        enabled=True,
        dry_run=True,
        timezone_name="Asia/Kolkata",
        project_init_ttl_days=90,
        rag_latest_ttl_days=180,
        rag_non_latest_ttl_days=90,
        batch_size=100,
    )

    candidate = SimpleNamespace(
        project_id="PR_123456_78",
        milvus_collection_name="EMtenant1_SOP_EN_PR_123456_78",
    )

    with (
        patch(
            "src.reinvention_ai_enterprise_memory.services.purge_service.ProjectRepository"
        ) as MockRepo,
        patch(
            "src.reinvention_ai_enterprise_memory.services.purge_service.get_milvus_adapter"
        ) as mock_get_milvus,
    ):
        repo = MockRepo.return_value
        repo.get_active_projects_older_than.return_value = [candidate]

        milvus = MagicMock()
        mock_get_milvus.return_value = milvus

        service = PurgeService(config)
        service._run_rag_purge = MagicMock(
            return_value={
                "candidate_count": 0,
                "purged_count": 0,
                "skipped_count": 0,
                "error_count": 0,
            }
        )
        service._try_acquire_lock = MagicMock(return_value=True)
        service._release_lock = MagicMock()
        summary = service.run_project_init_purge_once()

        assert summary["project_candidate_count"] == 1
        assert summary["skipped_count"] == 1
        assert summary["project_purged_count"] == 0
        milvus.drop_collection.assert_not_called()
        repo.mark_project_purged.assert_not_called()


def test_project_purge_hard_delete_marks_project_purged():
    config = PurgeSettings(
        enabled=True,
        dry_run=False,
        timezone_name="Asia/Kolkata",
        project_init_ttl_days=90,
        rag_latest_ttl_days=180,
        rag_non_latest_ttl_days=90,
        batch_size=100,
    )

    candidate = SimpleNamespace(
        project_id="PR_555555_55",
        milvus_collection_name="EMtenant1_SOP_EN_PR_555555_55",
    )

    with (
        patch(
            "src.reinvention_ai_enterprise_memory.services.purge_service.ProjectRepository"
        ) as MockRepo,
        patch(
            "src.reinvention_ai_enterprise_memory.services.purge_service.get_milvus_adapter"
        ) as mock_get_milvus,
    ):
        repo = MockRepo.return_value
        repo.get_active_projects_older_than.return_value = [candidate]
        repo.mark_project_purged.return_value = True

        milvus = MagicMock()
        milvus.drop_collection.return_value = True
        mock_get_milvus.return_value = milvus

        service = PurgeService(config)
        service._run_rag_purge = MagicMock(
            return_value={
                "candidate_count": 0,
                "purged_count": 0,
                "skipped_count": 0,
                "error_count": 0,
            }
        )
        service._try_acquire_lock = MagicMock(return_value=True)
        service._release_lock = MagicMock()
        summary = service.run_project_init_purge_once()

        assert summary["project_candidate_count"] == 1
        assert summary["project_purged_count"] == 1
        assert summary["error_count"] == 0
        milvus.drop_collection.assert_called_once_with(candidate.milvus_collection_name)
        repo.mark_project_purged.assert_called_once_with(candidate.project_id)
