#!/usr/bin/env bash
# make dev: start PostgreSQL (compose), apply migrations, then run the API, worker and web app as
# local processes.
#
# Ctrl-C (or closing the terminal) stops all three; a second Ctrl-C while they shut down kills
# them at once. If any one exits, the others are stopped too, so a crash is never hidden
# (tools/supervise.sh). PostgreSQL keeps running between sessions; `make dev-down` stops it.
set -euo pipefail

cd "$(dirname "$0")/.."
run="uv run --locked"

${run} python -m tools.local_env
docker compose up --detach --wait db
${run} foresight-migrate upgrade head

API_BASE_URL="$(${run} python -m tools.api_base_url)"
export API_BASE_URL
export NEXT_TELEMETRY_DISABLED=1

echo "make dev: API ${API_BASE_URL}/health/ready | web http://127.0.0.1:3000 | Ctrl-C stops" >&2
exec tools/supervise.sh \
  "${run} foresight-api --reload" \
  "${run} foresight-worker" \
  "pnpm --dir apps/web run dev"
