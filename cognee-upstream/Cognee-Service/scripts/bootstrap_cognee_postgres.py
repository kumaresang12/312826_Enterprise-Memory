"""One-shot bootstrap: create / repair the ``cognee_db`` database on Postgres.

Usage (from cognee venv, so asyncpg is importable)::

    cd C:\\Projects\\Reinv.AI\\cognee
    .\\.venv\\Scripts\\Activate.ps1
    python C:\\Projects\\Reinv.AI\\Branch\\May22\\IH\\Cognee-Service\\scripts\\bootstrap_cognee_postgres.py

What it does:
  1. Connect to the admin DB (default: ``postgres``).
  2. Look up ``cognee_db`` in ``pg_database``.
     * If missing → create it with ``ENCODING 'UTF8'`` + ICU locale ``en-US``
       (Postgres 16+ syntax) using ``TEMPLATE template0`` so we don't
       inherit the cluster's Windows code-page locale.
     * If present but encoding != UTF8 → DROP and recreate. Cognee's
       alembic migrations contain emoji (``🧠`` tutorial notebook
       names); a WIN1252-encoded DB rejects those writes with
       ``UntranslatableCharacterError``. Re-encoding an existing DB
       in-place is not supported by Postgres, so dropping is the only
       remedy. The DROP is GUARDED by an idempotent encoding check;
       on a clean install the DB is created UTF8 on the first run and
       never dropped again.
     * If present AND already UTF8 → leave alone.
  3. Verify login to the target DB with the same creds.

Reads connection params from these env vars (or the defaults below):

    PG_HOST       (default: localhost)
    PG_PORT       (default: 5432)
    PG_USER       (default: postgres)
    PG_PASSWORD   (default: postgres123)
    PG_ADMIN_DB   (default: postgres)        — the DB we connect to in order
                                                 to issue CREATE / DROP; must
                                                 already exist (it ships with
                                                 every postgres install).
    PG_TARGET_DB  (default: cognee_db)       — the DB cognee uses.
    PG_ICU_LOCALE (default: en-US)           — only honoured on Postgres 16+;
                                                 older versions silently fall
                                                 back to the cluster default.
    PG_FORCE_RECREATE (default: 0)           — set to 1 to drop+recreate
                                                 even if encoding is already
                                                 UTF8 (use to wipe cognee
                                                 state without psql).
"""

from __future__ import annotations

import asyncio
import os
import sys

import asyncpg


_REQUIRED_ENCODING = "UTF8"


async def _bootstrap() -> int:
    host = os.environ.get("PG_HOST", "localhost")
    port = int(os.environ.get("PG_PORT", "5432"))
    user = os.environ.get("PG_USER", "postgres")
    password = os.environ.get("PG_PASSWORD", "postgres123")
    admin_db = os.environ.get("PG_ADMIN_DB", "postgres")
    target_db = os.environ.get("PG_TARGET_DB", "cognee_db")
    icu_locale = os.environ.get("PG_ICU_LOCALE", "en-US")
    force_recreate = os.environ.get("PG_FORCE_RECREATE", "0") in {"1", "true", "True"}

    print(
        f"[bootstrap] connecting to {host}:{port} as {user!r}; admin DB={admin_db!r}"
    )
    try:
        admin_conn = await asyncpg.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=admin_db,
        )
    except Exception as exc:  # noqa: BLE001
        print(
            f"[bootstrap] FAILED to connect to admin DB {admin_db!r}: "
            f"{exc.__class__.__name__}: {exc}",
            file=sys.stderr,
        )
        print(
            "[bootstrap] check that Postgres is running on "
            f"{host}:{port} and the credentials are correct.",
            file=sys.stderr,
        )
        return 1

    try:
        server_version = await admin_conn.fetchval("SHOW server_version_num")
        server_major = int(server_version) // 10000  # e.g. 180001 -> 18
        print(
            f"[bootstrap] server major version: {server_major} "
            f"(numeric={server_version})"
        )

        existing_encoding = await admin_conn.fetchval(
            """
            SELECT pg_encoding_to_char(encoding)
              FROM pg_database
             WHERE datname = $1
            """,
            target_db,
        )

        needs_recreate = False
        if existing_encoding is None:
            print(f"[bootstrap] database {target_db!r} does not exist; will create")
            needs_create = True
        elif existing_encoding != _REQUIRED_ENCODING:
            print(
                f"[bootstrap] database {target_db!r} exists with encoding "
                f"{existing_encoding!r} (need {_REQUIRED_ENCODING!r}); "
                f"will DROP and recreate"
            )
            needs_recreate = True
            needs_create = True
        elif force_recreate:
            print(
                f"[bootstrap] database {target_db!r} encoding is "
                f"{existing_encoding!r} but PG_FORCE_RECREATE=1; "
                f"will DROP and recreate"
            )
            needs_recreate = True
            needs_create = True
        else:
            print(
                f"[bootstrap] database {target_db!r} already exists with "
                f"encoding {existing_encoding!r} — nothing to do."
            )
            needs_create = False

        if needs_recreate:
            # Kick any active sessions OFF cognee_db before DROP, otherwise
            # Postgres refuses with "database X is being accessed by other
            # users". Belt-and-braces: the cognee process should be stopped
            # before running this script.
            await admin_conn.execute(
                """
                SELECT pg_terminate_backend(pid)
                  FROM pg_stat_activity
                 WHERE datname = $1
                   AND pid <> pg_backend_pid()
                """,
                target_db,
            )
            await admin_conn.execute(f'DROP DATABASE "{target_db}"')
            print(f"[bootstrap] dropped database {target_db!r}")

        if needs_create:
            # ICU locale provider was added in Postgres 16 and makes the
            # DB's collation independent of the OS code-page. On older
            # servers we fall back to template0 + UTF8 only, accepting
            # whatever collation template0 carries.
            if server_major >= 16:
                ddl = (
                    f'CREATE DATABASE "{target_db}" '
                    f"WITH ENCODING '{_REQUIRED_ENCODING}' "
                    f"LOCALE_PROVIDER 'icu' "
                    f"ICU_LOCALE '{icu_locale}' "
                    f"TEMPLATE template0"
                )
            else:
                ddl = (
                    f'CREATE DATABASE "{target_db}" '
                    f"WITH ENCODING '{_REQUIRED_ENCODING}' "
                    f"TEMPLATE template0"
                )
            await admin_conn.execute(ddl)
            print(
                f"[bootstrap] created database {target_db!r} "
                f"(encoding={_REQUIRED_ENCODING}, ICU locale={icu_locale!r} "
                f"if server>=16)"
            )
    finally:
        await admin_conn.close()

    try:
        target_conn = await asyncpg.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=target_db,
        )
        version = await target_conn.fetchval("SELECT version()")
        encoding = await target_conn.fetchval("SHOW server_encoding")
        client_enc = await target_conn.fetchval("SHOW client_encoding")
        await target_conn.close()
    except Exception as exc:  # noqa: BLE001
        print(
            f"[bootstrap] FAILED to connect to {target_db!r} after create: "
            f"{exc.__class__.__name__}: {exc}",
            file=sys.stderr,
        )
        return 2

    print(
        f"[bootstrap] verified login to {target_db!r}; "
        f"server_encoding={encoding} client_encoding={client_enc}"
    )
    print(f"[bootstrap] server: {version}")
    print(
        f"[bootstrap] done. Cognee will create its schema "
        f"(users / datasets / data / acls / ...) on first startup."
    )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_bootstrap()))
