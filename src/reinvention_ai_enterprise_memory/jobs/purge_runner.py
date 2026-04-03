"""One-shot purge runner entrypoint."""

from __future__ import annotations

import json
import logging

from src.reinvention_ai_enterprise_memory.services.purge_service import (
    PurgeSettings,
    PurgeService,
)


logger = logging.getLogger(__name__)


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    config = PurgeSettings.from_env()
    service = PurgeService(config=config)
    summary = service.run_project_init_purge_once()
    print(json.dumps(summary))
    return 0 if summary.get("error_count", 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
