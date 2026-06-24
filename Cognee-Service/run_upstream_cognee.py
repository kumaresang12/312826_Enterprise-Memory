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

    NOTE (cognee 1.2+): ``cognee/__init__.py`` re-exports ``run_migrations``
    as a top-level attribute, so ``import cognee.run_migrations as x`` returns
    the *function*, not the module. We retrieve the actual module via
    ``sys.modules`` to avoid the AttributeError. Also, in ≥1.2 the function
    delegates in-process to ``modules.migrations.startup`` rather than
    spawning a subprocess, so we inspect the source and skip the replacement
    when the original is already in-process.
    """
    try:
        import cognee.run_migrations  # noqa — populates sys.modules
    except ImportError:
        print(
            "[run_upstream_cognee] cognee.run_migrations not importable — "
            "skipping in-process migration patch",
            file=sys.stderr,
        )
        return

    # cognee/__init__.py shadows 'cognee.run_migrations' with the function it
    # re-exports, so the attribute lookup returns the function.  The real
    # module object lives in sys.modules.
    _cog_mig = sys.modules.get("cognee.run_migrations")
    if _cog_mig is None:
        print(
            "[run_upstream_cognee] cognee.run_migrations absent from sys.modules — "
            "skipping in-process migration patch",
            file=sys.stderr,
        )
        return

    _run_fn = getattr(_cog_mig, "run_migrations", None)
    if _run_fn is None:
        print(
            "[run_upstream_cognee] run_migrations symbol not found in module — "
            "skipping in-process migration patch",
            file=sys.stderr,
        )
        return

    if getattr(_run_fn, "_inprocess_patched", False):
        return

    # In cognee ≥1.2 the function body just delegates to
    # modules.migrations.startup (already in-process, no subprocess).
    # Replacing it would break the fresh-DB bootstrap that lives in our
    # patched version, so only apply the replacement when subprocess usage
    # is detected.
    import inspect as _inspect
    try:
        _src = _inspect.getsource(_run_fn)
        if "subprocess" not in _src:
            print(
                "[run_upstream_cognee] cognee.run_migrations.run_migrations does not "
                "use subprocess (cognee ≥1.2 in-process path detected) — "
                "skipping subprocess-to-inprocess replacement; "
                "alembic loader patch is still active via the loader hook",
            )
            return
    except (OSError, TypeError):
        pass  # Can't inspect source; fall through to apply the patch anyway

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
            cfg.set_main_option("script_location", script_location_path)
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
    # Also update the package-level reference that cognee/__init__.py exports.
    try:
        import cognee as _cognee_pkg
        if getattr(_cognee_pkg, "run_migrations", None) is _run_fn:
            _cognee_pkg.run_migrations = _inprocess_run_migrations
    except Exception:  # noqa: BLE001
        pass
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

    async def _patched_aembedding(*args: Any, **kwargs: Any) -> Any:
        if "dimensions" in kwargs:
            kwargs.pop("dimensions", None)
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
            if "input" in kwargs:
                kwargs["input"] = _truncate_inputs(kwargs["input"])
            # Let the model truncate at the true token boundary too.
            kwargs.setdefault("truncate", "END")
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
        f"(max_chars={max_chars}, truncate=END) on litellm.aembedding"
    )


def _apply_ontology_extension_patch() -> None:
    """Allow .rdf files through Cognee's ontology upload endpoint.

    Why the patch?
    ==============

    Cognee's ontology upload handler validates the uploaded filename and
    rejects anything that does not end with ``.owl``. RDF/XML files
    (``.rdf``) use the same underlying serialisation as OWL/XML and parse
    correctly under ``graph.parse(data=content, format="xml")``, so the
    only barrier is this extension check.

    ``.ttl`` (Turtle) files are NOT unblocked here — Cognee's cognify path
    reads ontology content with ``format="xml"`` hardcoded, which cannot
    parse Turtle regardless of the extension. EM converts ``.ttl`` to
    OWL/XML in-memory before upload, so the file arriving at this endpoint
    is always XML-serialised.

    How the patch works
    ===================

    We locate the router function that handles ontology uploads and wrap its
    inner validation to accept both ``.owl`` and ``.rdf`` extensions. If the
    module structure differs across Cognee versions, the patch skips silently
    rather than crashing startup.

    Idempotent: marker attribute prevents double-application.

    Removing the patch in the future
    =================================

    Once upstream Cognee widens its extension check to include ``.rdf``,
    delete this function and its call in ``main()``.
    """
    try:
        import cognee.api.v1.settings.settings_router as _settings_router  # type: ignore[import-not-found]
    except ImportError:
        print(
            "[run_upstream_cognee] cognee settings router not importable — "
            "skipping ontology extension patch",
            file=sys.stderr,
        )
        return

    # Walk the router's routes to find the ontology upload handler.
    target_func = None
    for route in getattr(_settings_router.router, "routes", []):
        name = getattr(route, "name", "") or ""
        path = getattr(route, "path", "") or ""
        if "ontolog" in name.lower() or "ontolog" in path.lower():
            target_func = getattr(route, "endpoint", None)
            break

    if target_func is None:
        print(
            "[run_upstream_cognee] could not locate ontology upload route — "
            "skipping extension patch (verify route name/path in this Cognee version)",
            file=sys.stderr,
        )
        return

    if getattr(target_func, "_ext_patched", False):
        return

    import functools  # noqa: WPS433
    _original = target_func

    @functools.wraps(_original)
    async def _patched(*args: Any, **kwargs: Any) -> Any:
        # Normalise .rdf → .owl in the UploadFile so the downstream
        # extension check sees only .owl. Content is unchanged — RDF/XML
        # and OWL/XML are the same serialisation.
        upload = kwargs.get("file") or (args[0] if args else None)
        if upload is not None and hasattr(upload, "filename"):
            fname: str = upload.filename or ""
            if fname.lower().endswith(".rdf"):
                upload.filename = fname[:-4] + ".owl"
        return await _original(*args, **kwargs)

    _patched._ext_patched = True  # type: ignore[attr-defined]

    # Replace the endpoint on the route object so FastAPI dispatches our wrapper.
    for route in _settings_router.router.routes:
        if getattr(route, "endpoint", None) is _original:
            route.endpoint = _patched  # type: ignore[attr-defined]

    print(
        "[run_upstream_cognee] applied ontology extension patch "
        "(allows .rdf alongside .owl in ontology upload handler)"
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


def _apply_custom_retriever_patch() -> None:
    """Register the HybridRerankedRetriever for SearchType.GRAPH_COMPLETION.

    Must be called AFTER cognee internals are importable (i.e. after
    ``import cognee.api.client`` has run and the SDK is initialised) but
    BEFORE the first search request arrives.

    Why here and not at module-import time?
    Cognee lazily imports its retrieval registry the first time a search
    request arrives. Registering before the server starts ensures the
    registry sees our class from the very first call — no race window.

    Idempotent and import-failure-safe: ``register_custom_retrievers()``
    wraps every cognee import in try/except and returns False (with a
    warning log) rather than raising when a path is unavailable.
    """
    # Add the Cognee-Service directory to sys.path so the ``retrieval``
    # package is importable regardless of the working directory the
    # operator chose to launch from.
    import importlib
    _service_dir = str(Path(__file__).resolve().parent)
    if _service_dir not in sys.path:
        sys.path.insert(0, _service_dir)

    try:
        retrieval_mod = importlib.import_module("retrieval")
        ok = retrieval_mod.register_custom_retrievers()
        if ok:
            print(
                "[run_upstream_cognee] HybridRerankedRetriever registered "
                "for SearchType.GRAPH_COMPLETION"
            )
        else:
            print(
                "[run_upstream_cognee] custom retriever registration skipped "
                "(cognee SDK paths unavailable — see DEBUG logs)",
                file=sys.stderr,
            )
    except Exception as exc:
        print(
            f"[run_upstream_cognee] custom retriever registration failed: {exc}",
            file=sys.stderr,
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
    _apply_litellm_dimensions_patch()
    # Must run AFTER the dimensions-strip patch so it chains on top of it.
    _apply_cohere_embedding_truncation_patch()
    _apply_ontology_extension_patch()

    # Uvicorn 0.47.0 on Python 3.14.3 has a confirmed-broken ASGI
    # lifespan handler — the lifespan reaches ``yield`` (verified by
    # tracing) but uvicorn never fires its
    # ``Application startup complete`` callback, so the port is never
    # bound. The bypass below runs the lifespan in our own event loop
    # and tells uvicorn ``lifespan="off"`` to skip its broken code path.
    import cognee.api.client as _cognee_api  # type: ignore[import-not-found]
    _apply_uvicorn_lifespan_bypass_patch()
    # Register custom retrieval strategy AFTER cognee internals are
    # importable but BEFORE the server starts accepting requests.
    _apply_custom_retriever_patch()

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
