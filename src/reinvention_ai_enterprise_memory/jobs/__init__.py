"""Background and one-shot job entrypoints."""

from src.reinvention_ai_enterprise_memory.jobs.purge_runner import main as run_purge_job

__all__ = ["run_purge_job"]
