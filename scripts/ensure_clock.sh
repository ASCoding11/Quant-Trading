#!/usr/bin/env bash
# Start the clock (.github/workflows/clock.yml) if none is running or queued. Called by the other workflows'
# scheduled runs as a backup for the clock's own hourly watchdog, which GitHub often skips. Never fails the job.
set -u
REPO="${GITHUB_REPOSITORY:-ASCoding11/Quant-Trading}"
N=$(gh api "repos/$REPO/actions/workflows/clock.yml/runs?per_page=30" \
      --jq '[.workflow_runs[] | select(.status != "completed")] | length' 2>/dev/null) || { echo "clock check failed"; exit 0; }
if [ "${N:-1}" -eq 0 ]; then
  gh api -X POST "repos/$REPO/actions/workflows/clock.yml/dispatches" -f ref=main >/dev/null && echo "no clock was running - started one" || echo "clock start failed"
else
  echo "a clock is running ($N)"
fi
exit 0
