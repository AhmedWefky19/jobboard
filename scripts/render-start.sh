#!/usr/bin/env bash
# Start script for Render (and any host that hands us a $PORT).
#
# Render's disk is ephemeral and the SQLite file is not in the repository, so a
# fresh container starts with no data. This script seeds the database from the
# public API once - only when it is empty - and then starts gunicorn.
#
# Safe to run on every boot:
#   * it only fetches when the database is missing or has zero rows,
#   * it reads at most $JOBBOARD_SEED_PAGES pages (2 by default),
#   * it is capped by `timeout`, so a slow API cannot hold the boot,
#   * the API client already retries with a backoff and treats HTTP 429 as
#     retryable, so a rate limit ends in one failed attempt, not a request storm,
#   * if seeding fails the server still starts and shows its empty state.
set -euo pipefail

export PYTHONUNBUFFERED=1

PORT="${PORT:-10000}"
DB="${JOBBOARD_DB:-jobs.db}"
SEED_PAGES="${JOBBOARD_SEED_PAGES:-2}"
SEED_TIMEOUT="${JOBBOARD_SEED_TIMEOUT:-90}"

export JOBBOARD_DB="$DB"

needs_seed() {
    python - "$DB" <<'PY'
import sqlite3
import sys

path = sys.argv[1]
try:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    finally:
        conn.close()
except Exception:  # no file yet, or no table yet
    rows = 0
print("yes" if rows == 0 else "no")
PY
}

if [ "$(needs_seed)" = "yes" ]; then
    echo "jobboard: database '$DB' is empty - seeding up to $SEED_PAGES API page(s)"
    if timeout "$SEED_TIMEOUT" python -m jobboard fetch --pages "$SEED_PAGES" --quiet; then
        echo "jobboard: seed finished"
    else
        echo "jobboard: seed did not finish (API slow, rate limited or offline)."
        echo "jobboard: starting anyway - the page shows its empty state until data arrives."
    fi
else
    echo "jobboard: database '$DB' already has data - skipping seed"
fi

echo "jobboard: starting gunicorn on 0.0.0.0:$PORT"
exec gunicorn wsgi:app \
    --bind "0.0.0.0:$PORT" \
    --workers "${WEB_CONCURRENCY:-2}" \
    --threads 4 \
    --timeout 60 \
    --graceful-timeout 20 \
    --access-logfile - \
    --error-logfile -
