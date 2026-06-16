"""Portable launcher for the upstream Cognee 1.1 server.

This script wraps ``python -m cognee.api.client`` with **one** runtime
monkey-patch and changes nothing inside the cognee package itself, so a
``pip install --force-reinstall`` (or fresh deploy) is a no-op for this
workaround.

Why the patch?
==============

Cognee's ``LiteLLMEmbeddingEngine.embed_text`` always forwards
``dimensions=`` to ``litellm.aembedding``. LiteLLM's OpenAI-compatibility
code path (``litellm/utils.py``, function ``get_optional_params_embeddings``)
raises ``UnsupportedParamsError`` for any model name that doesn't start
with ``text-embedding-3-`` — and that branch raises **before** it consults
``litellm.drop_params``. The hint in litellm's own error message
("``set litellm.drop_params = True``") therefore does not actually fix
this case.

For our setup the embedding model is ``bedrock/cohere.embed-multilingual-v3``
fronted by a LiteLLM proxy. Cohere returns 1024-dim vectors natively, so
the ``dimensions`` kwarg is redundant anyway — we can safely strip it
before each call.

How the patch works
===================

We monkey-patch ``litellm.aembedding`` (the single function that the
engine ultimately calls) to drop a ``dimensions`` kwarg if present, then
delegate to the original. Nothing inside cognee is touched.

Operator instructions
=====================

Run this instead of ``python -m cognee.api.client``::

    cd C:\\Projects\\Reinv.AI\\cognee
    .\\.venv\\Scripts\\Activate.ps1
    python C:\\Projects\\Reinv.AI\\Branch\\May22\\IH\\Cognee-Service\\run_upstream_cognee.py

The cognee venv must be active so this script's interpreter resolves the
``cognee`` and ``litellm`` modules from there. The cognee ``.env`` (in
the venv's working directory) is loaded by cognee itself on import.

Removing the patch in the future
================================

If upstream cognee or litellm fixes the ``drop_params``/``dimensions``
gap (or if the LiteLLM proxy exposes the Cohere alias as
``text-embedding-3-...``), delete the ``_apply_litellm_dimensions_patch``
call below and run plain ``python -m cognee.api.client``.
"""

from __future__ import annotations

import os
import runpy
import sys
import threading
from pathlib import Path
from typing import Any


def _load_upstream_env() -> Path:
    """Load the upstream cognee ``.env`` into ``os.environ`` *before* we read paths.

    Cognee uses ``pydantic-settings.BaseSettings`` with ``env_file=".env"``
    to populate ``DATA_ROOT_DIRECTORY`` / ``SYSTEM_ROOT_DIRECTORY`` /
    ``CACHE_ROOT_DIRECTORY``. That happens lazily on first
    ``get_base_config()`` call — well after this launcher runs. Without
    a manual load step, ``os.environ.get(...)`` returns ``None`` here
    and we'd create the *default* ``.cognee_system`` / ``.data_storage``
    / ``.cognee_cache`` directories rather than the configured ones,
    so the Alembic migration would still hit
    ``unable to open database file`` against the actual configured
    path.

    Behaviour:
      1. If a ``.env`` exists in CWD, load it (typical operator setup:
         CWD is ``C:\\Projects\\Reinv.AI\\cognee``).
      2. ``override=False`` so genuine env vars (CI / container) win.
      3. If ``python-dotenv`` isn't importable (it ships with cognee
         via ``pydantic-settings``, but we don't want a hard dep here)
         we silently fall back to whatever ``os.environ`` already has.
    """
    cwd_env = Path.cwd() / ".env"
    if not cwd_env.is_file():
        return cwd_env
    try:
        from dotenv import load_dotenv  # type: ignore[import-not-found]
    except ImportError:
        print(
            "[run_upstream_cognee] python-dotenv not available — "
            "relying on existing os.environ for storage paths",
            file=sys.stderr,
        )
        return cwd_env
    load_dotenv(dotenv_path=cwd_env, override=False)
    print(f"[run_upstream_cognee] loaded env from {cwd_env}")
    return cwd_env


def _ensure_storage_directories() -> None:
    """Pre-create the storage roots cognee writes into.

    Why this is necessary
    ---------------------
    With ``ENABLE_BACKEND_ACCESS_CONTROL=true``, cognee forces
    ``REQUIRE_AUTHENTICATION=true`` and runs an Alembic migration over
    its SQLite user/principal/permission tables on startup. The SQLite
    driver only opens (it doesn't ``mkdir -p``) the file, so when the
    ``${SYSTEM_ROOT_DIRECTORY}/databases/`` directory is missing the
    migration fails with::

        sqlite3.OperationalError: unable to open database file

    The roots themselves (``DATA_ROOT_DIRECTORY``,
    ``SYSTEM_ROOT_DIRECTORY``, ``CACHE_ROOT_DIRECTORY``) are read from
    ``os.environ``, which we populated via :func:`_load_upstream_env`
    immediately above. Cognee defaults to ``./.data_storage`` /
    ``./.cognee_system`` / ``./.cognee_cache`` relative to CWD when
    they aren't set, so we fall back to those.

    Idempotent: ``mkdir(parents=True, exist_ok=True)`` is a no-op when
    the directory already exists. Safe to run on every launch.
    """
    cwd = Path.cwd()
    data_root = Path(os.environ.get("DATA_ROOT_DIRECTORY") or (cwd / ".data_storage"))
    system_root = Path(
        os.environ.get("SYSTEM_ROOT_DIRECTORY") or (cwd / ".cognee_system")
    )
    cache_root = Path(os.environ.get("CACHE_ROOT_DIRECTORY") or (cwd / ".cognee_cache"))

    # SQLite ``cognee_db`` file lives at SYSTEM_ROOT_DIRECTORY/databases/.
    # See cognee/infrastructure/databases/relational/config.py: RelationalConfig
    # fills ``db_path = os.path.join(system_root_directory, "databases")``.
    databases_dir = system_root / "databases"

    for path in (data_root, system_root, cache_root, databases_dir):
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            print(
                f"[run_upstream_cognee] WARNING: could not create {path}: {exc}",
                file=sys.stderr,
            )

    print(
        f"[run_upstream_cognee] storage roots ready: "
        f"data={data_root} system={system_root} cache={cache_root} "
        f"(plus {databases_dir})"
    )


def _apply_alembic_acl_migration_patch() -> None:
    """Make ``ab7e313804ae_permission_system_rework`` safe on fresh DBs.

    Why the patch?
    ==============

    Cognee 1.1 ships an Alembic data migration
    (``cognee/alembic/versions/ab7e313804ae_permission_system_rework.py``)
    that was written to convert an OLDER ``acls`` table shape (column
    ``data_id``) to a NEWER shape (column ``dataset_id``). Its
    ``upgrade()`` calls ``inspector.get_columns("acls")``
    unconditionally — which raises ``sqlalchemy.exc.NoSuchTableError``
    on a freshly-wiped database, because no earlier migration creates
    ``acls`` (the table is created at runtime by
    ``Base.metadata.create_all()`` from the ORM model in
    ``cognee/modules/users/models/ACL.py`` — which already uses the
    NEW shape with ``dataset_id``).

    Net effect on a fresh DB::

        sqlalchemy.exc.NoSuchTableError: acls

    The migration is meaningless on a fresh DB — there's no old data
    to rewrite — so the correct behaviour is to no-op.

    How the patch works
    ===================

    This is a TWO-LAYER patch because Cognee runs Alembic in a
    SUBPROCESS via ``subprocess.run([sys.executable, "-m", "alembic",
    "upgrade", "head"])`` (see ``cognee/run_migrations.py``). Patching
    only the migration module in this process would have zero effect —
    the subprocess has its own Python interpreter and module state.

    Layer 1 (this function): swap ``cognee.run_migrations.run_migrations``
    for an IN-PROCESS variant that uses the alembic library directly
    (``alembic.command.upgrade``). The migration now runs in the same
    interpreter as our launcher, so our other monkey-patches are visible.

    Layer 2 (this function, lower half): wrap
    ``alembic.util.load_python_file`` so that when Alembic loads the
    one problematic migration file, we replace its ``upgrade()`` with
    a guarded version that bails out if ``acls`` is absent.

    Alembic loads each migration via ``importlib.util.spec_from_file_location``
    every call (fresh module instance), so a regular ``import + patch``
    of the migration module would NOT reach the instance Alembic
    executes. Wrapping the loader is the reliable hook.

    Both ``alembic.util`` (the public re-export, which the script
    base uses) and ``alembic.util.pyfiles`` (the source) are patched
    in-place — same function-object swap, two namespaces.

    Idempotent: re-applying either layer is a no-op (marker attrs).

    Removing the patch in the future
    ================================

    Once upstream Cognee guards the call (target: add
    ``if not insp.has_table("acls"): return`` at the top of the
    migration's ``upgrade()``), this whole function can be deleted.
    The in-process ``run_migrations`` override is a side-improvement
    (cleaner error reporting, no subprocess hop) but isn't required
    for correctness once the migration itself is fixed.
    """
    _patch_alembic_loader()
    _patch_cognee_run_migrations()


def _patch_alembic_loader() -> None:
    """Wrap ``alembic.util.load_python_file`` to neutralise the ACL migration on fresh DBs."""
    try:
        from alembic.util import pyfiles as _pyfiles
        from alembic import util as _alembic_util
    except ImportError:
        print(
            "[run_upstream_cognee] alembic not importable — skipping ACL "
            "loader patch",
            file=sys.stderr,
        )
        return

    if getattr(_pyfiles.load_python_file, "_cognee_acl_patched", False):
        return

    _original_load = _pyfiles.load_python_file

    def _patched_load(dir_: Any, filename: Any) -> Any:
        module = _original_load(dir_, filename)
        name = str(filename).rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        if name == "ab7e313804ae_permission_system_rework.py":
            _wrap_acl_rework_upgrade(module)
        return module

    def _wrap_acl_rework_upgrade(module: Any) -> None:
        original_upgrade = getattr(module, "upgrade", None)
        if original_upgrade is None:
            return

        import sqlalchemy as sa  # noqa: WPS433
        from alembic import op  # noqa: WPS433

        def _safe_upgrade() -> None:
            conn = op.get_bind()
            insp = sa.inspect(conn)
            if not insp.has_table("acls"):
                print(
                    "[run_upstream_cognee] ab7e313804ae: 'acls' table "
                    "absent (fresh DB) — skipping permission_system_rework "
                    "data migration; table will be created by "
                    "Base.metadata.create_all() with the current shape"
                )
                return
            original_upgrade()

        module.upgrade = _safe_upgrade

    _patched_load._cognee_acl_patched = True  # type: ignore[attr-defined]
    _pyfiles.load_python_file = _patched_load
    _alembic_util.load_python_file = _patched_load
    print(
        "[run_upstream_cognee] applied fresh-DB safety patch on "
        "ab7e313804ae_permission_system_rework (loader hook)"
    )


def _patch_cognee_run_migrations() -> None:
    """Replace cognee's subprocess-based migration runner with an in-process one.

    Cognee 1.1 calls ``subprocess.run([sys.executable, "-m", "alembic",
    "upgrade", "head"])`` (see ``cognee/run_migrations.py``). We swap
    that for ``alembic.command.upgrade(cfg, "head")`` so the migration
    runs in our process — which means our loader patch above is
    active. As a bonus the user sees real exception tracebacks instead
    of captured subprocess stderr.

    Keeps the original ``async def`` signature so callers
    (``run_startup_migrations``) don't need to change.
    """
    try:
        import cognee.run_migrations as _cog_mig  # type: ignore[import-not-found]
    except ImportError:
        print(
            "[run_upstream_cognee] cognee.run_migrations not importable — "
            "skipping in-process migration patch",
            file=sys.stderr,
        )
        return

    if getattr(_cog_mig.run_migrations, "_inprocess_patched", False):
        return

    async def _inprocess_run_migrations() -> None:
        import asyncio as _asyncio
        import os
        import importlib.resources as pkg_resources
        from pathlib import Path
        from alembic.config import Config
        from alembic import command

        # ── 1. Ensure base ORM tables exist (fresh-DB bootstrap) ─────
        # Cognee's initial alembic migration (8057ae7329c2) is a no-op.
        # The base ORM tables (users, principals, permissions, datasets,
        # acls, data, group, group_permission, ...) are NORMALLY created
        # by ``db_engine.create_database()`` — which the lifespan only
        # calls if ``run_startup_migrations()`` RAISES. Our patched
        # migration runner above (and the upstream ACL bug fix) makes
        # the first call SUCCEED, which would silently skip the bootstrap
        # and leave ``users``/``principals``/``acls``/... missing.
        # Symptom: lifespan hangs on ``get_default_user()`` which queries
        # the users table.
        #
        # Calling ``create_database()`` here is idempotent — SQLAlchemy's
        # ``Base.metadata.create_all()`` issues ``CREATE TABLE IF NOT
        # EXISTS`` and no-ops on subsequent runs.
        from cognee.infrastructure.databases.relational import (
            get_relational_engine,
        )
        db_engine = get_relational_engine()
        await db_engine.create_database()
        print(
            "[run_upstream_cognee] ensured base ORM tables exist via "
            "Base.metadata.create_all() (fresh-DB bootstrap)"
        )

        # ── 2. Run alembic migrations in-process ─────────────────────
        # Escape hatch: set COGNEE_SKIP_ALEMBIC_MIGRATIONS=true to boot the
        # server WITHOUT running the alembic version upgrade. Step 1 above
        # already ran create_database() (Base.metadata.create_all), so the
        # base ORM tables exist and the API can start; the only thing
        # skipped here is the *versioned* alembic upgrade. Use this as a
        # temporary unblock when the alembic step itself keeps failing
        # (e.g. in cloud) but you still need the server up — then run the
        # migrations manually later (or unset the flag and restart).
        # Honor BOTH env names: SKIP_RELATIONAL_MIGRATIONS is the one cognee's
        # own run_migrations.py checks — but the launcher REPLACES that function
        # with this in-process runner, so that check never fires here. We must
        # re-check it ourselves (otherwise the flag is a silent no-op under the
        # launcher). COGNEE_SKIP_ALEMBIC_MIGRATIONS is accepted as an alias.
        _skip_truthy = ("1", "true", "yes", "on")
        _skip_alembic = (
            os.environ.get("SKIP_RELATIONAL_MIGRATIONS", "").strip().lower() in _skip_truthy
            or os.environ.get("COGNEE_SKIP_ALEMBIC_MIGRATIONS", "").strip().lower()
            in _skip_truthy
        )
        if _skip_alembic:
            print(
                "[run_upstream_cognee] SKIP_RELATIONAL_MIGRATIONS / "
                "COGNEE_SKIP_ALEMBIC_MIGRATIONS is set — SKIPPING alembic "
                "upgrade (base ORM tables already ensured via create_database). "
                "Run `alembic upgrade head` later to apply versioned migrations."
            )
            return

        package_root = str(pkg_resources.files("cognee"))
        alembic_ini_path = os.path.join(package_root, "alembic.ini")
        script_location_path = os.path.join(package_root, "alembic")

        if not os.path.exists(alembic_ini_path):
            raise FileNotFoundError(
                f"alembic.ini not found at {alembic_ini_path}"
            )
        if not os.path.exists(script_location_path):
            raise FileNotFoundError(
                f"Alembic scripts not found at {script_location_path}"
            )

        def _do_upgrade() -> None:
            # alembic.ini uses a relative ``script_location`` so we set
            # it explicitly to the absolute path; this also removes the
            # need to chdir(package_root) inside alembic itself.
            cfg = Config(alembic_ini_path)
            # ── DB URL / configparser-interpolation hardening ──────────
            # cognee's alembic.ini ships:
            #     sqlalchemy.url = %(SQLALCHEMY_DATABASE_URI)s
            # and env.py renders the engine URL (via URL.render_as_string,
            # which PERCENT-ENCODES the password) into SQLALCHEMY_DATABASE_URI.
            # When the password contains a special char (e.g. cloud RDS
            # ``changeme1234!`` → rendered ``changeme1234%21``) configparser's
            # default BasicInterpolation expands the ``%(...)s`` reference and
            # then re-scans the substituted value, choking on the ``%21`` with
            #     ValueError: invalid interpolation syntax ... at position N
            # (this is the localhost-vs-cloud difference: ``postgres123`` has
            # no ``%``). Two-part fix:
            #   1. Disable interpolation (swap in the no-op base Interpolation)
            #      so a literal ``%`` in the URL is never treated as syntax.
            #   2. Because (1) also neutralises the legitimate
            #      ``%(SQLALCHEMY_DATABASE_URI)s`` substitution, resolve the
            #      engine URL ourselves and set ``sqlalchemy.url`` directly to
            #      the concrete value SQLAlchemy can parse.
            # NOTE: this expects the RAW password in the env (DB_PASSWORD=
            # changeme1234!), NOT a pre-URL-encoded one — cognee builds the
            # URL with sqlalchemy.URL.create(), which encodes raw components
            # itself. A pre-encoded ``%21`` would be double-encoded to ``%2521``
            # and authenticate with the wrong password.
            import configparser as _configparser
            _file_config = cfg.file_config
            if _file_config is not None:
                _file_config._interpolation = _configparser.Interpolation()
            cfg.set_main_option("script_location", script_location_path)
            try:
                _uri = db_engine.db_uri
                _resolved_url = (
                    _uri
                    if isinstance(_uri, str)
                    else _uri.render_as_string(hide_password=False)
                )
                cfg.set_main_option("sqlalchemy.url", _resolved_url)
            except Exception as exc:  # noqa: BLE001
                print(
                    "[run_upstream_cognee] WARNING: could not pre-resolve "
                    f"sqlalchemy.url, falling back to alembic.ini: {exc}",
                    file=sys.stderr,
                )
            # Chdir for the duration of the call — env.py and some
            # migrations resolve relative paths against CWD.
            previous_cwd = Path.cwd()
            try:
                os.chdir(package_root)
                command.upgrade(cfg, "head")
            finally:
                os.chdir(previous_cwd)

        # Cognee's alembic env.py calls ``asyncio.run(...)`` inside
        # ``run_migrations_online()`` — which raises RuntimeError if
        # there's already a running event loop in the current thread.
        # cognee.api.client invokes this entire function from inside its
        # async startup hook, so we offload the synchronous alembic
        # call to a worker thread where a fresh event loop is allowed.
        await _asyncio.to_thread(_do_upgrade)

        print("[run_upstream_cognee] cognee alembic migrations completed (in-process)")

    _inprocess_run_migrations._inprocess_patched = True  # type: ignore[attr-defined]
    _cog_mig.run_migrations = _inprocess_run_migrations
    print(
        "[run_upstream_cognee] replaced cognee.run_migrations.run_migrations "
        "with in-process alembic runner"
    )

    # ── Diagnostic tracing for lifespan steps after migrations ──────
    # The user reported the startup hanging silently AFTER
    # ``[run_upstream_cognee] cognee alembic migrations completed
    # (in-process)`` was logged. To pinpoint which post-migration step
    # is the culprit (run_vector_migrations, get_default_user, or
    # FastAPI internals), wrap each of cognee's lifespan calls with a
    # short enter/exit print so we can see exactly where control is.
    _original_run_vector = getattr(_cog_mig, "run_vector_migrations", None)
    if _original_run_vector is not None and not getattr(
        _original_run_vector, "_traced", False
    ):
        async def _traced_run_vector_migrations() -> Any:
            print("[run_upstream_cognee] >> run_vector_migrations() starting")
            try:
                result = await _original_run_vector()
                print(
                    "[run_upstream_cognee] << run_vector_migrations() returned "
                    f"({type(result).__name__})"
                )
                return result
            except Exception as exc:
                print(
                    f"[run_upstream_cognee] !! run_vector_migrations() "
                    f"raised: {exc.__class__.__name__}: {exc}"
                )
                raise

        _traced_run_vector_migrations._traced = True  # type: ignore[attr-defined]
        _cog_mig.run_vector_migrations = _traced_run_vector_migrations

    # Also trace run_startup_migrations so we can see the gap between
    # run_migrations() returning and run_vector_migrations() starting.
    _original_run_startup = getattr(_cog_mig, "run_startup_migrations", None)
    if _original_run_startup is not None and not getattr(
        _original_run_startup, "_traced", False
    ):
        async def _traced_run_startup_migrations() -> Any:
            print("[run_upstream_cognee] >> run_startup_migrations() starting")
            try:
                result = await _original_run_startup()
                print(
                    "[run_upstream_cognee] << run_startup_migrations() returned"
                )
                return result
            except Exception as exc:
                print(
                    f"[run_upstream_cognee] !! run_startup_migrations() "
                    f"raised: {exc.__class__.__name__}: {exc}"
                )
                raise

        _traced_run_startup_migrations._traced = True  # type: ignore[attr-defined]
        _cog_mig.run_startup_migrations = _traced_run_startup_migrations

    # And the very next call after run_startup_migrations: get_default_user.
    # NB: cognee.api.client imports this via:
    #     from cognee.modules.users.methods import get_default_user
    # which reads the FUNCTION attribute on the package (not the
    # submodule of the same name). We patch the package attribute so
    # that import sees our traced wrapper.
    try:
        import cognee.modules.users.methods as _users_methods_pkg  # type: ignore[import-not-found]
    except ImportError:
        _users_methods_pkg = None  # type: ignore[assignment]

    if _users_methods_pkg is not None and not getattr(
        _users_methods_pkg.get_default_user, "_traced", False
    ):
        _original_gdu = _users_methods_pkg.get_default_user

        async def _traced_get_default_user() -> Any:
            print("[run_upstream_cognee] >> get_default_user() starting", flush=True)
            try:
                result = await _original_gdu()
                print(
                    "[run_upstream_cognee] << get_default_user() returned "
                    f"({getattr(result, 'email', '<no email>')})",
                    flush=True,
                )
                # If we never see the next uvicorn line ("Application
                # startup complete"), the issue is either the cognee
                # logger.info("Backend server has started") that runs
                # AFTER us in the lifespan, or stdout buffering of
                # uvicorn's own output. We can't put a print after
                # ``yield`` from here, but we CAN confirm the lifespan
                # is about to yield by printing right before returning
                # from this last awaited call.
                print(
                    "[run_upstream_cognee] (lifespan should now run "
                    "logger.info('Backend server has started') and yield)",
                    flush=True,
                )
                return result
            except Exception as exc:
                print(
                    f"[run_upstream_cognee] !! get_default_user() "
                    f"raised: {exc.__class__.__name__}: {exc}",
                    flush=True,
                )
                raise

        _traced_get_default_user._traced = True  # type: ignore[attr-defined]
        _users_methods_pkg.get_default_user = _traced_get_default_user

    print(
        "[run_upstream_cognee] installed lifespan tracing (run_startup_migrations / "
        "run_vector_migrations / get_default_user)"
    )


def _apply_sqlite_concurrency_patch() -> None:
    """Force every aiosqlite connection cognee opens into WAL mode +
    a long ``busy_timeout`` so concurrent writers never trip
    ``OperationalError: database is locked``.

    Why the patch?
    ==============

    Cognee 1.1 defaults to SQLite (via aiosqlite) for the relational
    store. SQLite serialises writes — only one writer can hold the
    write lock at a time. The cognee SQLAlchemy adapter
    (``cognee/infrastructure/databases/relational/sqlalchemy/SqlAlchemyAdapter.py``)
    creates the engine with::

        create_async_engine(
            connection_string,
            poolclass=NullPool,
            connect_args={**{"timeout": 30}, **final_connect_args},
        )

    That sets aiosqlite's connect-level ``timeout`` (which Python's
    sqlite3 driver maps to ``busy_timeout`` in milliseconds × 1000),
    but does NOT enable WAL mode and does NOT change
    ``synchronous``. The default rollback-journal mode means *any*
    write transaction blocks every reader AND every other writer for
    its whole duration, and cognify's internal pipelines fan out
    writes onto multiple aiosqlite connections — so the second
    writer just sees ``database is locked`` instantly.

    Observed symptom (with the per-file serialised ``cognee.add``
    workaround in Cognee-CodeGraph already in place)::

        OperationalError: database is locked
        [SQL: UPDATE data SET token_count=?, updated_at=? WHERE data.id = ?]

    That ``token_count`` UPDATE is emitted by tasks inside
    ``cognee.cognify`` (extract_chunks → write back token counts),
    which runs intra-pipeline concurrency that the CodeGraph
    serialisation cannot reach.

    How the patch works
    ===================

    We wrap ``SQLAlchemyAdapter.__init__`` so that for every NEW
    adapter instance whose connection string targets sqlite, we
    register a SQLAlchemy ``connect`` event listener on the
    underlying ``engine.sync_engine``. The listener runs four
    PRAGMAs on every fresh aiosqlite connection — including those
    cognee opens lazily long after this launcher exits:

      * ``journal_mode=WAL`` — Write-Ahead Logging. Concurrent
        readers don't block the writer (and vice-versa); only
        writer-vs-writer still serialises.
      * ``busy_timeout=60000`` — when a writer DOES collide with
        another writer, sleep up to 60 seconds for the lock instead
        of erroring out immediately. 60s easily covers normal
        cognify batches (the actual write transactions are short;
        the LLM calls happen OUTSIDE the open transaction).
      * ``synchronous=NORMAL`` — safe under WAL, much faster than
        ``FULL`` because it doesn't fsync after every transaction.
        SQLite still survives OS crashes, only loses the very last
        in-flight transaction on a HARD power loss.
      * ``temp_store=MEMORY`` — keep temp tables / sort buffers in
        RAM. Trivial speed-up for cognify's many small JOINs.

    Idempotent: the wrapper carries a marker attribute and bails
    if re-applied. The PRAGMAs themselves are also idempotent.

    Removing the patch in the future
    ================================

    Once upstream cognee tunes SQLite itself (target: set
    ``PRAGMA journal_mode=WAL`` + ``PRAGMA busy_timeout=...`` in
    ``SQLAlchemyAdapter.__init__``'s connect event), delete this
    function and the ``_apply_sqlite_concurrency_patch()`` call in
    ``main()``. Switching the upstream to PostgreSQL also makes
    this patch a no-op (the wrapper only acts on sqlite engines).
    """
    try:
        from cognee.infrastructure.databases.relational.sqlalchemy.SqlAlchemyAdapter import (  # type: ignore[import-not-found]
            SQLAlchemyAdapter,
        )
        from sqlalchemy import event  # type: ignore[import-not-found]
    except ImportError:
        print(
            "[run_upstream_cognee] cognee SQLAlchemyAdapter not importable — "
            "skipping SQLite concurrency patch",
            file=sys.stderr,
        )
        return

    if getattr(SQLAlchemyAdapter.__init__, "_sqlite_concurrency_patched", False):
        return

    _original_adapter_init = SQLAlchemyAdapter.__init__

    def _patched_adapter_init(
        self: Any,
        connection_string: str,
        connect_args: Any = None,
        pool_args: Any = None,
    ) -> None:
        # Let cognee build the engine normally first.
        _original_adapter_init(
            self,
            connection_string,
            connect_args=connect_args,
            pool_args=pool_args,
        )

        # Only sqlite needs PRAGMA tuning. Other dialects (postgres,
        # mysql, ...) ignore this block entirely.
        if "sqlite" not in connection_string:
            return

        engine = getattr(self, "engine", None)
        if engine is None:
            return

        # For async engines, SQLAlchemy exposes the sync facade
        # via ``.sync_engine``; that's what event hooks attach to.
        sync_engine = getattr(engine, "sync_engine", engine)

        @event.listens_for(sync_engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection: Any, _record: Any) -> None:
            # ``dbapi_connection`` here is the AsyncAdapt wrapper
            # around aiosqlite. Its ``cursor()``/``execute()`` are
            # sync facades that internally bridge to the running
            # asyncio loop via SQLAlchemy's greenlet shim, so we
            # can issue PRAGMAs as if this were a regular DB-API
            # connection.
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA busy_timeout=60000")
                cursor.execute("PRAGMA synchronous=NORMAL")
                cursor.execute("PRAGMA temp_store=MEMORY")
            finally:
                cursor.close()

        print(
            f"[run_upstream_cognee] applied SQLite concurrency PRAGMAs "
            f"(WAL + busy_timeout=60s + synchronous=NORMAL) on "
            f"{connection_string}"
        )

    _patched_adapter_init._sqlite_concurrency_patched = True  # type: ignore[attr-defined]
    SQLAlchemyAdapter.__init__ = _patched_adapter_init  # type: ignore[method-assign]
    print(
        "[run_upstream_cognee] installed SQLite concurrency patch on "
        "SQLAlchemyAdapter.__init__ (PRAGMAs apply to every new aiosqlite "
        "connection)"
    )


def _apply_duckdb_json_extension_patch() -> None:
    """Ensure DuckDB's ``json`` extension is available for every connection.

    Why this is needed
    ------------------
    In some upstream environments, cognee executes DuckDB SQL that uses JSON
    functions before the extension is loaded. DuckDB then raises:

        Binder exception: Extension: json is an official extension and has not
        been installed.

    This commonly surfaces as ``POST /api/v1/add`` -> 500.

    Patch behaviour
    ---------------
    Wrap ``duckdb.connect`` so each new connection tries ``LOAD json`` first
    (fast path), then best-effort ``INSTALL json`` + ``LOAD json`` once if
    needed. We intentionally keep this non-fatal: if an environment is fully
    offline and cannot install extensions, startup still proceeds and logs a
    clear warning.
    """
    try:
        import duckdb  # type: ignore[import-not-found]
    except ImportError:
        print(
            "[run_upstream_cognee] duckdb not importable — skipping DuckDB "
            "json extension patch",
            file=sys.stderr,
        )
        return

    if getattr(duckdb.connect, "_duckdb_json_patched", False):
        return

    _original_connect = duckdb.connect
    _install_lock = threading.Lock()
    _install_attempted = False

    def _ensure_json(conn: Any) -> None:
        nonlocal _install_attempted

        try:
            conn.execute("LOAD json")
            return
        except Exception:
            pass

        with _install_lock:
            if not _install_attempted:
                _install_attempted = True
                for stmt in ("INSTALL json", "INSTALL json FROM core"):
                    try:
                        conn.execute(stmt)
                        break
                    except Exception:
                        continue

        last_exc: Exception | None = None
        for stmt in ("LOAD json", "LOAD json FROM core"):
            try:
                conn.execute(stmt)
                return
            except Exception as exc:
                last_exc = exc

        if last_exc is not None:
            raise last_exc

    def _patched_connect(*args: Any, **kwargs: Any) -> Any:
        conn = _original_connect(*args, **kwargs)
        try:
            _ensure_json(conn)
        except Exception as exc:
            print(
                "[run_upstream_cognee] WARNING: could not install/load DuckDB "
                f"json extension on this connection ({exc}).",
                file=sys.stderr,
            )
        return conn

    _patched_connect._duckdb_json_patched = True  # type: ignore[attr-defined]
    duckdb.connect = _patched_connect
    print(
        "[run_upstream_cognee] installed DuckDB json extension patch "
        "(auto LOAD/INSTALL on connect)"
    )


def _apply_kuzu_json_extension_patch() -> None:
    """Install Kuzu JSON extension on-demand when LOAD fails in subprocess mode.

    Why this is needed
    ------------------
    Cognee's graph path initializes Ladybug/Kuzu and calls
    ``conn.load_extension("JSON")``. In fresh environments this can fail with:

        Binder exception: Extension: json ... has not been installed.

    We patch the client-side proxy ``load_extension`` to attempt an install via
    ``execute(...)`` and then retry ``load_extension`` once.
    """
    try:
        from cognee.infrastructure.databases.graph.kuzu.subprocess import proxy as _proxy  # type: ignore[import-not-found]
    except ImportError:
        print(
            "[run_upstream_cognee] kuzu subprocess proxy not importable — "
            "skipping Kuzu json extension patch",
            file=sys.stderr,
        )
        return

    patched_classes: list[str] = []

    for attr_name, attr_value in vars(_proxy).items():
        if not isinstance(attr_value, type):
            continue
        if not hasattr(attr_value, "load_extension"):
            continue

        load_fn = getattr(attr_value, "load_extension")
        if not callable(load_fn):
            continue
        if getattr(load_fn, "_kuzu_json_patched", False):
            patched_classes.append(attr_name)
            continue

        _original_load_extension = load_fn

        def _patched_load_extension(self: Any, name: str, _orig: Any = _original_load_extension) -> Any:
            try:
                return _orig(self, name)
            except Exception as exc:
                msg = str(exc).lower()
                target = str(name).strip().lower()
                if target != "json" or "not been installed" not in msg:
                    raise

                install_errors: list[str] = []
                install_statements = (
                    "install json;",
                    "install extension json;",
                    "INSTALL json;",
                    "INSTALL EXTENSION JSON;",
                )

                def _try_exec_sql(stmt: str) -> bool:
                    # 1) Direct connection methods if exposed by this proxy object.
                    for method_name in ("execute", "query", "run", "sql"):
                        method = getattr(self, method_name, None)
                        if callable(method):
                            try:
                                method(stmt)
                                return True
                            except Exception as method_exc:
                                install_errors.append(
                                    f"{method_name}({stmt}) -> {method_exc}"
                                )

                    # 2) Raw session call (matches the existing load_extension path).
                    session = getattr(self, "_session", None)
                    handle_id = getattr(self, "handle_id", None)
                    request_cls = getattr(_proxy, "Request", None)
                    if session is None or request_cls is None:
                        return False

                    op_names = (
                        "OP_EXECUTE",
                        "OP_EXECUTE_STATEMENT",
                        "OP_QUERY",
                        "OP_EXECUTE_QUERY",
                        "OP_RUN",
                    )
                    op_values = [getattr(_proxy, op_name) for op_name in op_names if hasattr(_proxy, op_name)]

                    arg_shapes = (
                        (stmt,),
                        (stmt, None),
                        (stmt, []),
                        (stmt, {}, None),
                    )
                    for op in op_values:
                        for args_shape in arg_shapes:
                            try:
                                req = request_cls(op=op, handle_id=handle_id, args=args_shape)
                                session.call(req)
                                return True
                            except Exception as call_exc:
                                install_errors.append(
                                    f"session.call(op={op}, args={args_shape}) -> {call_exc}"
                                )
                    return False

                executed = False
                for stmt in install_statements:
                    if _try_exec_sql(stmt):
                        executed = True
                        break

                if not executed:
                    print(
                        "[run_upstream_cognee] WARNING: Kuzu JSON install attempts failed: "
                        + " | ".join(install_errors),
                        file=sys.stderr,
                    )
                    # Fail-open for constrained environments where extension
                    # download is blocked/unavailable. This keeps ingestion
                    # paths alive; graph features that strictly require JSON
                    # extension may still degrade later, but we avoid a hard
                    # 500 at add-time.
                    return None

                try:
                    return _orig(self, name)
                except Exception as retry_exc:
                    if "not been installed" in str(retry_exc).lower():
                        print(
                            "[run_upstream_cognee] WARNING: Kuzu JSON extension still "
                            "unavailable after install attempt; continuing without it.",
                            file=sys.stderr,
                        )
                        return None
                    raise

        _patched_load_extension._kuzu_json_patched = True  # type: ignore[attr-defined]
        setattr(attr_value, "load_extension", _patched_load_extension)
        patched_classes.append(attr_name)

    if not patched_classes:
        print(
            "[run_upstream_cognee] no Kuzu proxy classes with load_extension found; "
            "Kuzu json extension patch not applied",
            file=sys.stderr,
        )
        return

    print(
        "[run_upstream_cognee] installed Kuzu json extension patch on classes: "
        + ", ".join(patched_classes)
    )


def _apply_litellm_dimensions_patch() -> None:
    """Wrap ``litellm.aembedding`` to drop the unsupported ``dimensions`` kwarg.

    Idempotent: re-applying is harmless because we attach a marker
    attribute and bail out if it's already present.
    """
    try:
        import litellm  # type: ignore
    except ImportError:
        print(
            "[run_upstream_cognee] litellm is not importable — is the cognee "
            "venv active? Run `.venv\\Scripts\\Activate.ps1` first.",
            file=sys.stderr,
        )
        raise

    if getattr(litellm.aembedding, "_dim_strip_patched", False):
        return

    _original_aembedding = litellm.aembedding
    _embed_debug = os.getenv("EMBED_DEBUG_LOG", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )

    async def _patched_aembedding(*args: Any, **kwargs: Any) -> Any:
        if "dimensions" in kwargs:
            kwargs.pop("dimensions", None)
        if _embed_debug:
            # Log the EXACT payload that reaches the proxy (post dimensions
            # strip), so a WORKING and a FAILING machine can be diffed for
            # the `#/embedding_types` error. api_key is never logged.
            _inp = kwargs.get("input")
            _preview = _inp
            if isinstance(_inp, list):
                _preview = f"<list len={len(_inp)}> first={repr(_inp[0])[:80] if _inp else None}"
            elif isinstance(_inp, str):
                _preview = repr(_inp[:80])
            _safe = {
                k: v
                for k, v in kwargs.items()
                if k not in ("api_key", "input", "messages")
            }
            print(
                "[run_upstream_cognee/EMBED_DEBUG] aembedding kwargs="
                f"{_safe} has_dimensions={'dimensions' in kwargs} "
                f"input={_preview}",
                file=sys.stderr,
                flush=True,
            )
        return await _original_aembedding(*args, **kwargs)

    _patched_aembedding._dim_strip_patched = True  # type: ignore[attr-defined]
    _patched_aembedding.__wrapped__ = _original_aembedding  # type: ignore[attr-defined]

    litellm.aembedding = _patched_aembedding
    print(
        "[run_upstream_cognee] applied dimensions-strip patch on litellm.aembedding"
    )


def _apply_cohere_embedding_truncation_patch() -> None:
    """Truncate Cohere embedding inputs so they never exceed the model limit.

    Why the patch?
    ==============

    The embedding model is ``cohere.embed-multilingual-v3`` (fronted by a
    LiteLLM proxy → Bedrock). Cohere embed caps each input text at ~512
    tokens / ~2048 characters. Cognee's chunker and its generated
    ``TextSummary`` nodes routinely exceed that (observed inputs of
    3000+ chars), and Bedrock rejects the whole batch with **HTTP 422**.

    Critically, litellm surfaces that 422 as ``BadRequestError`` — NOT
    ``ContextWindowExceededError`` — so cognee's built-in split-and-pool
    fallback in ``LiteLLMEmbeddingEngine.embed_text`` (which only catches
    ``ContextWindowExceededError``) never triggers. The call retries 7×
    with backoff and then aborts the entire ``cognify`` pipeline. At
    scale this manifests as a multi-hour "hang" (retry storm across many
    oversize chunks) and the server eventually going unresponsive.

    How the patch works
    ===================

    Wrap ``litellm.aembedding`` (chaining on top of the dimensions-strip
    patch) so that, for any model whose name contains ``cohere``, we:

      * Hard-truncate every input string to ``EMBED_MAX_INPUT_CHARS``
        characters (default 2048) — a deterministic guarantee the
        request stays within the documented Bedrock char limit.
      * Also pass ``truncate="END"`` so Bedrock/Cohere truncates at the
        real *token* boundary if 2048 chars still exceeds 512 tokens for
        very dense text. Belt-and-suspenders.

    Trade-off: content past the limit is not embedded, which can reduce
    retrieval fidelity for very long chunks. That is an accepted POC
    limitation (and itself a finding) — correctness/availability of the
    pipeline takes priority over embedding the tail of oversize chunks.

    Removing the patch in the future
    ================================

    The proper upstream fix is to size chunks to the embedding model's
    max input (or have cognee map provider 422s to
    ``ContextWindowExceededError`` so its split-and-pool path runs).
    Once either lands, delete this function and its call in ``main()``.
    """
    try:
        import litellm  # type: ignore
    except ImportError:
        print(
            "[run_upstream_cognee] litellm not importable — skipping "
            "cohere embedding truncation patch",
            file=sys.stderr,
        )
        return

    if getattr(litellm.aembedding, "_cohere_truncate_patched", False):
        return

    max_chars = int(os.getenv("EMBED_MAX_INPUT_CHARS", "2048"))
    # Bedrock Cohere requires `embedding_types` as a JSON ARRAY. The central
    # LiteLLM proxy intermittently emits it as a bare STRING ("float"), which
    # Bedrock rejects: "Malformed input request: #/embedding_types: expected
    # type: JSONArray, found: String". We don't own the proxy, so we send the
    # param explicitly as a proper array; if the proxy honors a client-supplied
    # value it forwards the array instead of generating the broken string.
    # Toggle off with EMBED_FORCE_FLOAT_TYPES=false. Safe either way: with
    # LITELLM_DROP_PARAMS=True an unsupported param is silently dropped.
    _force_float_types = os.getenv(
        "EMBED_FORCE_FLOAT_TYPES", "true"
    ).strip().lower() in ("1", "true", "yes", "on")
    _original_aembedding = litellm.aembedding

    def _truncate_inputs(value: Any) -> Any:
        if isinstance(value, str):
            return value[:max_chars]
        if isinstance(value, list):
            return [
                (item[:max_chars] if isinstance(item, str) else item)
                for item in value
            ]
        return value

    async def _patched_aembedding(*args: Any, **kwargs: Any) -> Any:
        model = str(kwargs.get("model", ""))
        if "cohere" in model.lower():
            # Clip whichever slot actually carries the input. cognee uses
            # input= today, but litellm also accepts texts= or a positional
            # first arg. Cover all three so an oversized string can never
            # reach Bedrock's hard 2048-char Cohere wall ("Malformed input
            # request: #/texts/N: expected maxLength: 2048").
            clipped = False
            for key in ("input", "texts"):
                if key in kwargs:
                    kwargs[key] = _truncate_inputs(kwargs[key])
                    clipped = True
            if not clipped and args:
                args = (_truncate_inputs(args[0]),) + tuple(args[1:])
            # Let the model truncate at the true token boundary too.
            kwargs.setdefault("truncate", "END")
            if _force_float_types:
                kwargs.setdefault("embedding_types", ["float"])
        return await _original_aembedding(*args, **kwargs)

    _patched_aembedding._cohere_truncate_patched = True  # type: ignore[attr-defined]
    # Preserve the dimensions-strip marker so a re-run of that patch is
    # still a no-op (the underlying call is already dimension-stripped).
    _patched_aembedding._dim_strip_patched = getattr(  # type: ignore[attr-defined]
        _original_aembedding, "_dim_strip_patched", False
    )
    _patched_aembedding.__wrapped__ = _original_aembedding  # type: ignore[attr-defined]

    litellm.aembedding = _patched_aembedding
    print(
        f"[run_upstream_cognee] applied cohere embedding truncation patch "
        f"(max_chars={max_chars}, truncate=END, "
        f"embedding_types={'[float]' if _force_float_types else 'off'}) "
        f"on litellm.aembedding"
    )


def _apply_uvicorn_lifespan_bypass_patch() -> None:
    """Bypass uvicorn's ASGI lifespan protocol — known broken on Py 3.14.

    Symptom this fixes
    ------------------
    On Python 3.14.3 + uvicorn 0.47.0, the FastAPI lifespan reaches
    ``yield`` cleanly (confirmed by our trace prints) but uvicorn's
    ``LifespanOn`` handler never marks startup complete, so the port is
    never bound. The server appears hung even though the cognee app is
    fully initialised.

    Strategy
    --------
    We replace ``cognee.api.client.start_api_server`` with a version
    that:

      1. Imports the cognee FastAPI ``app``.
      2. ``async with app.router.lifespan_context(app)``  — runs all
         startup code (migrations, default-user creation, ...) in
         OUR event loop. When this yields, startup is fully done.
      3. Configures uvicorn with ``lifespan="off"`` so it skips its
         own (broken) lifespan handler and immediately binds the port.
      4. ``await server.serve()`` keeps the app running for the
         duration of the lifespan context.

    Net effect: same operational behaviour (migrations run, port
    bound, default user created), without ever invoking the buggy
    uvicorn lifespan code path.

    Idempotent: marker attribute prevents double-application.
    """
    try:
        import cognee.api.client as _client_mod  # type: ignore[import-not-found]
    except ImportError:
        print(
            "[run_upstream_cognee] cognee.api.client not importable — "
            "skipping uvicorn lifespan bypass",
            file=sys.stderr,
        )
        return

    if getattr(_client_mod.start_api_server, "_lifespan_bypass", False):
        return

    _original_start = _client_mod.start_api_server

    def _patched_start_api_server(host: str = "0.0.0.0", port: int = 8000) -> None:
        import asyncio as _asyncio
        import uvicorn as _uvicorn

        app = _client_mod.app

        async def _run() -> None:
            print(
                "[run_upstream_cognee/bypass] >> entering lifespan_context "
                "manually (uvicorn lifespan=off)",
                flush=True,
            )
            async with app.router.lifespan_context(app):
                print(
                    "[run_upstream_cognee/bypass] >> lifespan startup complete; "
                    f"starting uvicorn on {host}:{port}",
                    flush=True,
                )
                # NOTE: do NOT pass ``log_config=None``. That suppresses
                # uvicorn's own logger entirely, including the startup
                # banner (``Uvicorn running on http://0.0.0.0:8091``)
                # AND all per-request access lines. The result is a
                # silent process that looks dead from the outside even
                # though it's serving traffic fine. We let uvicorn use
                # its default LOGGING_CONFIG so operators see the
                # banner + access log as usual; ``access_log=True`` is
                # explicit for clarity.
                config = _uvicorn.Config(
                    app,
                    host=host,
                    port=port,
                    lifespan="off",
                    access_log=True,
                )
                server = _uvicorn.Server(config)
                await server.serve()
                print(
                    "[run_upstream_cognee/bypass] << uvicorn server exited; "
                    "running shutdown phase",
                    flush=True,
                )

        _asyncio.run(_run())

    _patched_start_api_server._lifespan_bypass = True  # type: ignore[attr-defined]
    _client_mod.start_api_server = _patched_start_api_server
    print(
        "[run_upstream_cognee] installed uvicorn lifespan bypass "
        "(runs lifespan in our loop, uvicorn lifespan=off)"
    )


def _apply_lifespan_tracing_patch() -> None:
    """Wrap the FastAPI lifespan so we can see what happens AFTER our
    ``get_default_user`` trace runs.

    The user reported the server hanging silently after
    ``<< get_default_user() returned (default_user@example.com)`` was
    logged. Only two lines remain between that and the ``yield`` that
    completes uvicorn startup:

        logger.info("Backend server has started")
        yield

    Both are fast in principle but cognee uses structlog with a file
    handler that has been observed to block under unusual conditions
    (Windows + Python 3.14 + lock contention on the log file).

    We wrap the cognee lifespan to inject plain-print tracing before
    the implicit ``logger.info`` step, around the yield boundary, and
    after the yield (shutdown). Since the cognee app is constructed
    lazily inside ``cognee.api.client``, we hook ``FastAPI.__init__``
    so we can intercept the ``lifespan=`` kwarg at construction time.

    Idempotent: marker attribute prevents double-wrapping.
    """
    try:
        import fastapi  # type: ignore[import-not-found]
    except ImportError:
        print(
            "[run_upstream_cognee] fastapi not importable — skipping "
            "lifespan tracing patch",
            file=sys.stderr,
        )
        return

    if getattr(fastapi.FastAPI.__init__, "_lifespan_traced", False):
        return

    _original_init = fastapi.FastAPI.__init__

    def _patched_init(self: Any, *args: Any, **kwargs: Any) -> None:
        original_lifespan = kwargs.get("lifespan", None)
        if original_lifespan is not None and not getattr(
            original_lifespan, "_lifespan_traced", False
        ):
            from contextlib import asynccontextmanager  # noqa: WPS433

            @asynccontextmanager
            async def _traced_lifespan(app: Any) -> Any:
                print(
                    "[run_upstream_cognee] >> lifespan(app) entered "
                    "(startup phase begins)",
                    flush=True,
                )
                try:
                    async with original_lifespan(app) as ctx:
                        print(
                            "[run_upstream_cognee] >> lifespan reached yield "
                            "(startup complete; serving requests now)",
                            flush=True,
                        )
                        yield ctx
                        print(
                            "[run_upstream_cognee] >> lifespan resumed after "
                            "yield (shutdown phase begins)",
                            flush=True,
                        )
                except Exception as exc:
                    print(
                        f"[run_upstream_cognee] !! lifespan raised "
                        f"{exc.__class__.__name__}: {exc}",
                        flush=True,
                    )
                    raise
                finally:
                    print(
                        "[run_upstream_cognee] << lifespan exited",
                        flush=True,
                    )

            _traced_lifespan._lifespan_traced = True  # type: ignore[attr-defined]
            kwargs["lifespan"] = _traced_lifespan
        return _original_init(self, *args, **kwargs)

    _patched_init._lifespan_traced = True  # type: ignore[attr-defined]
    fastapi.FastAPI.__init__ = _patched_init  # type: ignore[method-assign]
    print(
        "[run_upstream_cognee] installed FastAPI lifespan wrapper "
        "(traces startup → yield → shutdown boundary)"
    )


def _force_unbuffered_stdout() -> None:
    """Disable stdout/stderr buffering so trace prints flush immediately.

    Without this, on Windows + Python 3.14, ``print()`` lines emitted by
    our launcher AND uvicorn's ``Application startup complete`` line
    can sit in a buffer until the next forced flush, making it look
    like startup hangs even when the server is fully up.

    Equivalent to ``python -u`` but without requiring the operator to
    change their command line.
    """
    try:
        sys.stdout.reconfigure(line_buffering=True, write_through=True)  # type: ignore[attr-defined]
        sys.stderr.reconfigure(line_buffering=True, write_through=True)  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        # reconfigure() exists on Python 3.7+ TextIOWrappers but may
        # fail under odd console replacements; ignore.
        pass
    # Also set the env var so any subprocess we (or cognee) spawns
    # inherits unbuffered mode.
    os.environ.setdefault("PYTHONUNBUFFERED", "1")


def _preload_libmagic() -> None:
    """Short-circuit ``ctypes.util.find_library`` so ``python-magic`` does not hang.

    Why the patch?
    ==============

    On Windows + Python 3.14, ``magic.loader.load_lib()`` calls
    ``ctypes.util.find_library('magic')`` and four other prefix
    variants. Each call shells out / scans ``%PATH%`` and is
    pathologically slow (observed >180s wall time, effectively a hang)
    on this combo, blocking the entire ``unstructured`` → ``cognee``
    import chain right after the ``auth posture`` log line.

    Crucially, ``magic/__init__.py`` calls ``loader.load_lib()`` at
    module top level, so any monkey-patch of ``magic.loader.load_lib``
    has to be installed *before* the first ``import magic`` runs —
    and we can't safely ``import magic.loader`` ourselves because
    that triggers ``magic/__init__.py`` (the very thing that hangs).

    How the patch works
    ===================

    We intercept ``ctypes.util.find_library`` itself: when called with
    any ``magic``-related name, return the absolute path to the
    bundled ``libmagic.dll`` that ``python-magic-bin`` ships at
    ``site-packages/magic/libmagic/libmagic.dll``. For every other
    name we delegate to the original.

    Result: when ``magic/__init__.py`` later runs and ``load_lib``
    yields ``find_library('magic')`` as the first candidate, it gets
    the absolute path immediately, ``ctypes.CDLL(...)`` succeeds, and
    no other slow ``find_library`` calls run.

    Idempotent: marker attribute on the patched function prevents
    double-wrapping. No-op on non-Windows or when the bundled DLL is
    absent (caller can fall back to the system libmagic or skip
    unstructured loader entirely).
    """
    if sys.platform not in ("win32", "cygwin"):
        return

    # Locate the bundled DLL without importing ``magic`` (that import
    # is what hangs). ``python-magic-bin`` always lays it out at
    # ``<site-packages>/magic/libmagic/libmagic.dll``.
    import sysconfig  # noqa: WPS433

    site_packages = sysconfig.get_paths().get("purelib")
    if not site_packages:
        return
    bundled_dll = Path(site_packages) / "magic" / "libmagic" / "libmagic.dll"
    if not bundled_dll.is_file():
        print(
            f"[run_upstream_cognee] libmagic bundled DLL not found at "
            f"{bundled_dll} — skipping preload (python-magic may hang)",
            file=sys.stderr,
        )
        return

    # ``add_dll_directory`` ensures any sibling DLLs the magic library
    # depends on (zlib, regex) are also resolvable when CDLL loads it.
    try:
        os.add_dll_directory(str(bundled_dll.parent))  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass

    # libmagic needs its compiled definitions file. python-magic-bin ships
    # ``magic.mgc`` next to the DLL; point libmagic at it explicitly so it
    # doesn't fall back to default Unix paths that don't exist on Windows.
    mgc_file = bundled_dll.parent / "magic.mgc"
    if mgc_file.is_file():
        os.environ.setdefault("MAGIC", str(mgc_file))

    import ctypes.util as _ctypes_util  # noqa: WPS433

    if getattr(_ctypes_util.find_library, "_libmagic_shortcut", False):
        return

    _original_find_library = _ctypes_util.find_library
    _magic_names = {
        "magic", "libmagic", "magic1", "libmagic-1",
        "cygmagic-1", "msys-magic-1",
    }
    _bundled_path = str(bundled_dll)

    def _patched_find_library(name: str) -> Any:
        if name and name.lower() in _magic_names:
            return _bundled_path
        return _original_find_library(name)

    _patched_find_library._libmagic_shortcut = True  # type: ignore[attr-defined]
    _ctypes_util.find_library = _patched_find_library
    print(
        f"[run_upstream_cognee] short-circuited ctypes.util.find_library for "
        f"libmagic → {bundled_dll} (avoids slow %PATH% scan on Windows + Py3.14)"
    )


def _mount_code_wrapper_endpoints(app: Any) -> None:
    """Mount the structural code-graph wrapper router onto the cognee app.

    Enterprise-Memory (and any sibling) stays SDK-free: it clones +
    tree-sitter-parses repos itself and POSTs node/edge JSON to
    ``/api/v1/code/datapoints``, which this process turns into cognee
    ``DataPoint``s via ``add_data_points``. The wrapper lives in the
    ``upstream_ext`` package next to this launcher (this script's
    directory is on ``sys.path`` when run directly), so it can import the
    cognee SDK from the active venv.

    A mount failure is logged but NON-fatal — the core cognee endpoints
    still serve, and the operator sees exactly why the code endpoints are
    missing.
    """
    try:
        from upstream_ext.code_router import router as _code_router
    except Exception as exc:  # noqa: BLE001
        print(
            "[run_upstream_cognee] WARNING: could not mount code wrapper "
            f"endpoints ({type(exc).__name__}: {exc}). /api/v1/code/* will "
            "be unavailable; structural code-graph ingestion is disabled.",
            flush=True,
        )
        return
    app.include_router(_code_router)
    print(
        "[run_upstream_cognee] mounted structural code-graph wrapper at "
        "/api/v1/code/* (add_data_points + summarize_code over HTTP)",
        flush=True,
    )


def _apply_milvus_vector_adapter_patch() -> None:
    """Register the vendored Milvus adapter when VECTOR_DB_PROVIDER=milvus."""
    if os.getenv("VECTOR_DB_PROVIDER", "").strip().lower() != "milvus":
        return

    try:
        from cognee.infrastructure.databases.vector.use_vector_adapter import (
            use_vector_adapter,
        )
    except ImportError as exc:
        print(
            "[run_upstream_cognee] could not import cognee use_vector_adapter "
            f"({exc}); cannot register Milvus adapter.",
            file=sys.stderr,
        )
        return

    transport = os.getenv("MILVUS_TRANSPORT", "grpc").strip().lower()

    if transport == "rest":
        try:
            from upstream_ext.milvus_rest_adapter import MilvusRestAdapter as _Adapter
        except ImportError as exc:
            print(
                "[run_upstream_cognee] MILVUS_TRANSPORT=rest but REST adapter "
                f"could not be imported ({exc}).",
                file=sys.stderr,
            )
            return
        adapter_path = "upstream_ext.milvus_rest_adapter.MilvusRestAdapter"
    else:
        try:
            from upstream_ext.milvus_adapter import MilvusAdapter as _Adapter
        except ImportError as exc:
            print(
                "[run_upstream_cognee] VECTOR_DB_PROVIDER=milvus (grpc) but "
                f"Milvus adapter could not be imported ({exc}). Install "
                "pymilvus in the upstream image.",
                file=sys.stderr,
            )
            return
        adapter_path = "upstream_ext.milvus_adapter.MilvusAdapter"

    use_vector_adapter("milvus", _Adapter)
    print(
        "[run_upstream_cognee] registered Milvus vector adapter "
        f"(MILVUS_TRANSPORT={transport} -> {adapter_path})"
    )


def _apply_milvus_dataset_database_handler_patch() -> None:
    """Register Milvus dataset handler for backend access control."""
    if os.getenv("VECTOR_DB_PROVIDER", "").strip().lower() != "milvus":
        return

    try:
        from cognee.infrastructure.databases.dataset_database_handler import (
            use_dataset_database_handler,
        )
    except ImportError as exc:
        print(
            "[run_upstream_cognee] could not import dataset handler registry "
            f"({exc}); cannot register Milvus dataset handler.",
            file=sys.stderr,
        )
        return

    try:
        from upstream_ext.milvus_dataset_database_handler import (
            MilvusDatasetDatabaseHandler,
        )
    except ImportError as exc:
        print(
            "[run_upstream_cognee] could not import MilvusDatasetDatabaseHandler "
            f"({exc}); cannot enable Milvus access control.",
            file=sys.stderr,
        )
        return

    use_dataset_database_handler("milvus", MilvusDatasetDatabaseHandler, "milvus")

    try:
        import cognee.context_global_variables as _cgv

        if "milvus" not in _cgv.VECTOR_DBS_WITH_MULTI_USER_SUPPORT:
            _cgv.VECTOR_DBS_WITH_MULTI_USER_SUPPORT.append("milvus")
    except Exception as exc:  # noqa: BLE001
        print(
            "[run_upstream_cognee] registered Milvus handler but could not add "
            f"'milvus' to VECTOR_DBS_WITH_MULTI_USER_SUPPORT ({exc}).",
            file=sys.stderr,
        )

    print(
        "[run_upstream_cognee] registered Milvus dataset-database handler "
        "(set VECTOR_DATASET_DATABASE_HANDLER=milvus for per-dataset routing)"
    )


def main() -> None:
    # Order matters: .env first → os.environ correct → storage paths
    # resolve to the configured locations, not the defaults. Alembic
    # patch must be applied before `cognee.api.client` runs migrations.
    # FastAPI lifespan wrapper must be applied before FastAPI() runs
    # (i.e. before cognee.api.client imports).
    _force_unbuffered_stdout()
    _load_upstream_env()
    _ensure_storage_directories()
    _preload_libmagic()
    _apply_lifespan_tracing_patch()
    _apply_alembic_acl_migration_patch()
    _apply_sqlite_concurrency_patch()
    _apply_duckdb_json_extension_patch()
    _apply_kuzu_json_extension_patch()
    _apply_litellm_dimensions_patch()
    # Must run AFTER the dimensions-strip patch so it chains on top of it.
    _apply_cohere_embedding_truncation_patch()
    _apply_milvus_vector_adapter_patch()
    _apply_milvus_dataset_database_handler_patch()

    # Uvicorn 0.47.0 on Python 3.14.3 has a confirmed-broken ASGI
    # lifespan handler — the lifespan reaches ``yield`` (verified by
    # tracing) but uvicorn never fires its
    # ``Application startup complete`` callback, so the port is never
    # bound. The bypass below runs the lifespan in our own event loop
    # and tells uvicorn ``lifespan="off"`` to skip its broken code path.
    import cognee.api.client as _cognee_api  # type: ignore[import-not-found]
    _apply_uvicorn_lifespan_bypass_patch()

    # Mount EM's structural code-graph wrapper endpoints onto the cognee
    # app. ``app`` is fully built here and the lifespan has NOT run yet
    # (it runs inside the patched start_api_server), so include_router is
    # safe. This is the single place the structural code path touches the
    # cognee SDK; siblings reach it over plain HTTP.
    _mount_code_wrapper_endpoints(_cognee_api.app)

    # IMPORTANT: do NOT use runpy.run_module here. ``runpy.run_module(
    # "cognee.api.client", run_name="__main__")`` re-executes the
    # module in a fresh namespace, which redefines ``start_api_server``
    # locally and ignores our patched version in
    # ``sys.modules['cognee.api.client']``. Instead call the patched
    # function directly — it carries the lifespan bypass.
    host = os.getenv("HTTP_API_HOST", "0.0.0.0")
    port = int(os.getenv("HTTP_API_PORT", "8091"))
    _cognee_api.start_api_server(host=host, port=port)


if __name__ == "__main__":
    main()
