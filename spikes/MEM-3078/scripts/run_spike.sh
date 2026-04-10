#!/usr/bin/env sh
set -eu

BASE_URL="${1:-http://localhost:8000}"

run_scenario() {
  scenario="$1"
  cache_mode="$2"
  parallel="$3"
  requests="$4"
  concurrency="$5"

  curl -sS -X POST "${BASE_URL}/load-test" \
    -H "Content-Type: application/json" \
    -d "{\"scenario\":\"${scenario}\",\"cache_mode\":\"${cache_mode}\",\"parallel\":${parallel},\"requests\":${requests},\"concurrency\":${concurrency}}" >/dev/null
}

run_scenario cold none false 50 10
run_scenario warm_full full false 50 10
run_scenario partial_rag rag false 50 10
run_scenario parallel_full full true 100 50

curl -sS "${BASE_URL}/analysis"
