#!/usr/bin/env python3
"""
check_migration_state.py

Usage:
    python check_migration_state.py
Environment variables:
    DATABASE_URL - The SQLAlchemy database URL
    TEST_DOWNGRADE_CYCLE - Set to 'True' to attempt downgrade+upgrade cycle
"""

import os
import sys
from pathlib import Path
from importlib import import_module
from sqlalchemy import create_engine, text
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.runtime.migration import MigrationContext
from alembic import command

def main():
    # -----------------------------
    # Setup
    # -----------------------------
    repo_root = Path("/app")
    print(f"  Repo root: {repo_root}")

    DATABASE_URL = os.environ.get("DATABASE_URL")
    if not DATABASE_URL:
        print("  ERROR: DATABASE_URL not set")
        return 1
    print(f"  Using DATABASE_URL: {DATABASE_URL}")

    alembic_ini_path = repo_root / "alembic.ini"
    if not alembic_ini_path.exists():
        print(f"  ERROR: alembic.ini not found at {alembic_ini_path}")
        return 1
    print(f"  Found alembic.ini at {alembic_ini_path}")

    migrations_dir = repo_root / "migrations"
    if not migrations_dir.exists():
        print(f"  ERROR: migrations directory not found at {migrations_dir}")
        return 1

    test_downgrade_cycle = os.environ.get("TEST_DOWNGRADE_CYCLE", "False").lower() == "true"

    # -----------------------------
    #  Load Alembic config
    # -----------------------------
    alembic_cfg = Config(str(alembic_ini_path))
    alembic_cfg.set_main_option("sqlalchemy.url", DATABASE_URL)
    script = ScriptDirectory.from_config(alembic_cfg)

    # -----------------------------
    #  Get head revisions
    # -----------------------------
    heads = script.get_heads()
    print(f"  Alembic head revision(s): {heads}")

    # -----------------------------
    # Get current DB revision
    # -----------------------------
    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        context = MigrationContext.configure(conn)
        current = context.get_current_heads()
    print(f"  Current DB revision(s): {current}")

    if set(heads) == set(current):
        print(f"  Database is at head revision(s): {current}")
    else:
        print(f"  Database is NOT at head. Current: {current}, Head: {heads}")

    # -----------------------------
    # Verify migration files
    # -----------------------------
    print("\n  Checking migration files for upgrade/downgrade...")
    errors = 0
    migration_files = sorted((migrations_dir / "versions").glob("*.py"))
    if not migration_files:
        print("  No migration files found!")
        return 1

    for f in migration_files:
        module_name = f"migrations.versions.{f.stem}"
        try:
            module = import_module(module_name)
        except Exception as e:
            print(f"  Failed to import {f.name}: {e}")
            errors += 1
            continue

        has_upgrade = hasattr(module, "upgrade")
        has_downgrade = hasattr(module, "downgrade")
        status = []
        status.append("upgrade  " if has_upgrade else "upgrade  ")
        status.append("downgrade  " if has_downgrade else "downgrade  ")
        print(f"  - {f.name}: {', '.join(status)}")
        if not (has_upgrade and has_downgrade):
            errors += 1

    if errors == 0:
        print("  All migration files have valid upgrade() and downgrade() functions")
    else:
        print(f"  {errors} migration files have missing functions")
        return 1

    # -----------------------------
    # Optional: Test downgrade + upgrade cycle
    # -----------------------------
    if test_downgrade_cycle:
        print("\n  Testing downgrade + upgrade cycle on temporary DB...")

        tmp_db_url = DATABASE_URL.rsplit("/", 1)[0] + "/enterprise_memory_test"
        tmp_engine = create_engine(tmp_db_url)

        # Create temporary test DB if it doesn't exist
        with tmp_engine.connect() as conn:
            conn.execute(text("COMMIT"))
            try:
                conn.execute(text("CREATE DATABASE enterprise_memory_test"))
                print(f"  Temporary test DB created: enterprise_memory_test")
            except Exception as e:
                print(f"  Database already exists or creation failed: {e}")

        # Run downgrade -> upgrade on temporary DB
        tmp_cfg = Config(str(alembic_ini_path))
        tmp_cfg.set_main_option("sqlalchemy.url", tmp_db_url)
        try:
            print("  Downgrading to base...")
            command.downgrade(tmp_cfg, "base")
            print("  Upgrading back to head...")
            command.upgrade(tmp_cfg, "head")
            print("  Downgrade + upgrade cycle successful")
        except Exception as e:
            print(f"  Downgrade/upgrade cycle failed: {e}")
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())