#!/bin/sh
set -eu

RUN_DB_MIGRATIONS="${RUN_DB_MIGRATIONS:-true}"
RUN_FOR_COMMAND="false"

if [ "$#" -ge 1 ] && [ "$1" = "uvicorn" ]; then
  RUN_FOR_COMMAND="true"
fi

if [ "$#" -ge 2 ] && [ "$1" = "opentelemetry-instrument" ] && [ "$2" = "uvicorn" ]; then
  RUN_FOR_COMMAND="true"
fi

if [ "$RUN_DB_MIGRATIONS" = "true" ] && [ "$RUN_FOR_COMMAND" = "true" ]; then
  echo "Running Alembic migrations..."
  alembic upgrade head
  echo "Alembic migrations completed."
else
  echo "Skipping Alembic migrations for command: $*"
fi

exec "$@"
