# Migrations Developer Guide

This project uses Alembic for schema versioning.

## Prerequisites

- Set DATABASE_URL, or set POSTGRES_HOST, POSTGRES_PORT, POSTGRES_USER,
  POSTGRES_PASSWORD, and POSTGRES_DB.

## Common Commands

- Apply latest migration:
  - alembic upgrade head
- Roll back one revision:
  - alembic downgrade -1
- Create a new revision:
  - alembic revision -m "describe change"
- Create a new autogenerate revision:
  - alembic revision --autogenerate -m "describe change"

## Container Behavior

- The container entrypoint runs alembic upgrade head before starting uvicorn.
- Set RUN_DB_MIGRATIONS=false to skip migration execution at startup.
