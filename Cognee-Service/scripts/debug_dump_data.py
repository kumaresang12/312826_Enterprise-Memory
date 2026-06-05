"""Throwaway: dump the contents of cognee_db data / datasets / users tables.

This is a debugging aid to figure out why ``cognify_pipeline`` is reading
``raw_data_location`` paths that point at a per-tenant directory which
does not exist on disk. Specifically:

  1. List recent ``data`` rows so we can see what ``raw_data_location``
     paths cognee.add is writing.
  2. List ``datasets`` rows to identify the owner of each dataset and
     when it was created.
  3. List ``users`` so we can map ``owner_id`` -> ``tenant_id`` and
     compare the tenant-id suffix against the failing path
     ``data\\<UUID>\\text_<hash>.txt``.

Safe to delete after the cognify-FileNotFoundError investigation closes.
"""

from __future__ import annotations

import asyncio
import os

import asyncpg


async def go() -> None:
    host = os.environ.get("PG_HOST", "localhost")
    port = int(os.environ.get("PG_PORT", "5432"))
    user = os.environ.get("PG_USER", "postgres")
    password = os.environ.get("PG_PASSWORD", "postgres123")
    database = os.environ.get("PG_DB", "cognee_db")

    c = await asyncpg.connect(
        host=host, port=port, user=user, password=password, database=database
    )
    try:
        n_data = await c.fetchval("SELECT COUNT(*) FROM data")
        print(f"[debug] data rows: {n_data}")
        rows = await c.fetch(
            "SELECT id, name, raw_data_location, created_at, owner_id "
            "FROM data ORDER BY created_at DESC LIMIT 5"
        )
        for r in rows:
            print(f"  created_at={r['created_at']}")
            print(f"    name={r['name']!r}")
            print(f"    owner_id={r['owner_id']}")
            print(f"    raw_data_location={r['raw_data_location']}")

        n_ds = await c.fetchval("SELECT COUNT(*) FROM datasets")
        print(f"[debug] datasets rows: {n_ds}")
        drows = await c.fetch(
            "SELECT id, name, owner_id, created_at FROM datasets ORDER BY created_at DESC"
        )
        for r in drows:
            print(
                f"  created_at={r['created_at']}  ds_id={r['id']}  "
                f"name={r['name']!r}  owner_id={r['owner_id']}"
            )

        n_u = await c.fetchval("SELECT COUNT(*) FROM users")
        print(f"[debug] users rows: {n_u}")
        urows = await c.fetch("SELECT id, email, tenant_id FROM users")
        for r in urows:
            print(
                f"  user_id={r['id']}  email={r['email']!r}  "
                f"tenant_id={r['tenant_id']}"
            )
    finally:
        await c.close()


if __name__ == "__main__":
    asyncio.run(go())
