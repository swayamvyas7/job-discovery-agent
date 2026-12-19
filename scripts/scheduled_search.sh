#!/usr/bin/env bash
# ==============================================================================
# Daily Scheduled Search Workflow
# Can be run via macOS cron, launchd, or OpenClaw cron
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
LOCK_FILE="/tmp/job_discovery_search.lock"
LOG_FILE="$PROJECT_ROOT/logs/scheduled_search.log"

mkdir -p "$PROJECT_ROOT/logs"

# Ensure single execution with lockfile
if [ -e "$LOCK_FILE" ]; then
    PID=$(cat "$LOCK_FILE" 2>/dev/null || true)
    if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
        echo "$(date '+%Y-%m-%d %H:%M:%S') - Another search is already in progress (PID: $PID). Skipping." >> "$LOG_FILE"
        exit 0
    fi
fi

echo "$$" > "$LOCK_FILE"
trap 'rm -f "$LOCK_FILE"' EXIT

echo "========================================================================" >> "$LOG_FILE"
echo "$(date '+%Y-%m-%d %H:%M:%S') - Starting scheduled non-technical job discovery" >> "$LOG_FILE"

cd "$PROJECT_ROOT"

# Run search using virtual environment Python
if [ -f "$PROJECT_ROOT/.venv/bin/python" ]; then
    PYTHON_BIN="$PROJECT_ROOT/.venv/bin/python"
else
    PYTHON_BIN="$(which python3)"
fi

"$PYTHON_BIN" "$PROJECT_ROOT/scripts/run_search.py" >> "$LOG_FILE" 2>&1

echo "$(date '+%Y-%m-%d %H:%M:%S') - Scheduled job search completed successfully." >> "$LOG_FILE"
