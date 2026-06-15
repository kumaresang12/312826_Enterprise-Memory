"""Coordinated wipe of ALL cognee stores so a fresh ingest starts clean.

Why this script exists
----------------------
Cognee 1.1 splits its state across FOUR stores:

  1. Postgres — relational metadata (datasets, data, users, ACLs, …).
  2. LanceDB — vector embeddings (sits under
     ``<SYSTEM_ROOT_DIRECTORY>/databases``).
  3. Kuzu/Ladybug — graph store (also under
     ``<SYSTEM_ROOT_DIRECTORY>/databases``).
  4. Local files — text copies of ingested source files (under
     ``<DATA_ROOT_DIRECTORY>/<tenant_or_user_id>/``).

Every Data row in Postgres has a ``raw_data_location`` URI that points
into store #4. Every graph node in #3 has a ``data_id`` that joins back
to store #1. Wipe ONE store and leave the others alone and you get
dangling references, the most painful of which is::

    FileNotFoundError: Storage directory does not exist:
        'C:\\Projects\\Reinv.AI\\cognee\\data\\<tenant_id>'
        ... text_<hash>.txt

… which is what made us write this script in the first place. The
default ``bootstrap_cognee_postgres.py`` is **idempotent** (only drops
when encoding is wrong), so once the DB is created UTF-8 the only way
to wipe Postgres via that path is ``PG_FORCE_RECREATE=1``. This
helper bundles that with the on-disk wipes so the three stores stay
in lockstep.

What this script does
---------------------
1. DROPs and recreates ``cognee_db`` on Postgres
   (delegates to ``bootstrap_cognee_postgres.py`` with
   ``PG_FORCE_RECREATE=1``).
2. Deletes ``<SYSTEM_ROOT_DIRECTORY>\\databases`` (Lance + Kuzu).
3. Deletes ``<DATA_ROOT_DIRECTORY>`` recursively (text copies).
4. Recreates the empty parent directories so cognee can write into
   them on its next startup (cognee's storage code requires the parent
   dir to exist before ``ensure_directory_exists`` will run).

You must STOP these processes before running this script (the script
refuses to wipe directories while another process still holds open
handles on Kuzu/Lance; on Windows that produces partial deletes):

  - Upstream cognee server (default port 8091)
  - Cognee-CodeGraph service (default port 8093)
  - Cognee-Migration service if it's been pointed at the same DB

Usage
-----

::

    cd C:\\Projects\\Reinv.AI\\cognee
    .\\.venv\\Scripts\\Activate.ps1
    python C:\\Projects\\Reinv.AI\\Branch\\May22\\IH\\Cognee-Service\\scripts\\reset_cognee_state.py

Reads roots from the upstream cognee ``.env`` so they always match
what the running services see. Override with::

    COGNEE_DATA_ROOT     full override for DATA_ROOT_DIRECTORY
    COGNEE_SYSTEM_ROOT   full override for SYSTEM_ROOT_DIRECTORY
    COGNEE_ENV_PATH      path to the upstream cognee .env
                          (default: C:\\Projects\\Reinv.AI\\cognee\\.env)
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def _load_upstream_env() -> dict[str, str]:
    """Best-effort load of upstream .env values we care about.

    We do NOT export them into ``os.environ`` here — this script wants
    explicit, visible values for the wipe operations. We just need
    DATA_ROOT_DIRECTORY and SYSTEM_ROOT_DIRECTORY.
    """
    env_path = Path(
        os.environ.get(
            "COGNEE_ENV_PATH", r"C:\Projects\Reinv.AI\cognee\.env"
        )
    )
    out: dict[str, str] = {}
    if not env_path.is_file():
        print(
            f"[reset] WARNING: upstream env file not found at {env_path}; "
            f"falling back to defaults.",
            file=sys.stderr,
        )
        return out

    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        out[key] = value
    return out


def _wipe_dir(path: Path, label: str) -> None:
    if not path.exists():
        print(f"[reset] {label}: {path} (does not exist; nothing to wipe)")
        return
    print(f"[reset] {label}: wiping {path} …")
    try:
        shutil.rmtree(path)
        print(f"[reset] {label}: wiped")
    except OSError as exc:  # noqa: BLE001
        print(
            f"[reset] {label}: FAILED to wipe {path}: "
            f"{exc.__class__.__name__}: {exc}",
            file=sys.stderr,
        )
        print(
            f"[reset] {label}: this usually means a cognee process "
            f"(upstream server, CodeGraph, Migration) still has the "
            f"Lance/Kuzu files open. Stop those services and rerun.",
            file=sys.stderr,
        )
        raise


def _bootstrap_postgres_force_recreate() -> None:
    """Re-invoke the existing bootstrap script with PG_FORCE_RECREATE=1.

    Reuses the same logic (encoding detection, ICU locale, login
    verification) so we never have two slightly different versions of
    "create cognee_db".
    """
    bootstrap = (
        Path(__file__).resolve().parent / "bootstrap_cognee_postgres.py"
    )
    if not bootstrap.is_file():
        raise FileNotFoundError(
            f"bootstrap script not found at {bootstrap}; this script "
            f"depends on it for the Postgres wipe step."
        )

    env = os.environ.copy()
    env["PG_FORCE_RECREATE"] = "1"

    print(f"[reset] postgres: running {bootstrap.name} with PG_FORCE_RECREATE=1 …")
    result = subprocess.run(
        [sys.executable, str(bootstrap)], env=env, check=False
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"bootstrap script exited with code {result.returncode}; "
            f"see its output above."
        )
    print("[reset] postgres: wiped + recreated")


def main() -> int:
    print("[reset] coordinated cognee state wipe starting")
    print(
        "[reset] reminder: STOP upstream cognee (port 8091) and "
        "Cognee-CodeGraph (port 8093) before running this. If either "
        "is still running on Windows the rmtree of Lance/Kuzu files "
        "will fail with a sharing-violation error."
    )

    env = _load_upstream_env()
    data_root = Path(
        os.environ.get(
            "COGNEE_DATA_ROOT",
            env.get("DATA_ROOT_DIRECTORY", r"C:\Projects\Reinv.AI\cognee\data"),
        )
    )
    system_root = Path(
        os.environ.get(
            "COGNEE_SYSTEM_ROOT",
            env.get(
                "SYSTEM_ROOT_DIRECTORY", r"C:\Projects\Reinv.AI\cognee\system"
            ),
        )
    )
    databases_dir = system_root / "databases"

    print(f"[reset] DATA_ROOT_DIRECTORY   = {data_root}")
    print(f"[reset] SYSTEM_ROOT_DIRECTORY = {system_root}")
    print(f"[reset] (system databases at  {databases_dir})")

    # On-disk wipes BEFORE Postgres so if a process is still holding
    # files open we fail before we destructively touch Postgres.
    _wipe_dir(databases_dir, "lance+kuzu store")
    _wipe_dir(data_root, "text copies (data root)")

    # Recreate empty parents so cognee's first write doesn't trip on a
    # missing top-level dir. ensure_directory_exists creates leaf dirs
    # but assumes parents are reachable.
    data_root.mkdir(parents=True, exist_ok=True)
    databases_dir.mkdir(parents=True, exist_ok=True)
    print(f"[reset] recreated empty {data_root}")
    print(f"[reset] recreated empty {databases_dir}")

    # Postgres LAST so a failure in the on-disk wipes can't leave
    # an empty Postgres pointing at deleted files (the exact bug this
    # script was written to prevent).
    _bootstrap_postgres_force_recreate()

    print("[reset] done. All three cognee stores are now empty + consistent.")
    print(
        "[reset] next: restart upstream cognee (port 8091), then "
        "Cognee-CodeGraph (port 8093), then trigger a fresh ingest."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
