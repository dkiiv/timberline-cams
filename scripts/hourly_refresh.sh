#!/usr/bin/env bash
# Hourly Timberline snow-report refresh — runs from this host's system crontab
# (GitHub's schedule event never fired for dkiiv/timberline-cams; this is the
# reliable path). Scrapes timberlinelodge.com/conditions -> data/conditions.json
# -> commits + pushes so GitHub Pages serves it same-origin.
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG="$REPO/.refresh.log"
cd "$REPO" || exit 1
{
  echo "=== $(date -u '+%F %T') UTC ==="
  # Stay current with remote (the GH Action backup may have committed too).
  if ! git pull --rebase origin main >>"$LOG" 2>&1; then
    git rebase --abort >>"$LOG" 2>&1 || true
    echo "WARN: pull --rebase failed; continuing with local state"
  fi
  if python3 scripts/fetch_conditions.py >>"$LOG" 2>&1; then
    git add data/conditions.json
    if ! git diff --cached --quiet; then
      git -c user.name=snow-report-bot \
          -c user.email=snow-report-bot@users.noreply.github.com \
          commit -m "chore: hourly snow report refresh (cron $(date -u '+%F %H:%M') UTC)" >>"$LOG" 2>&1
      if git push origin main >>"$LOG" 2>&1; then
        echo "pushed OK"
      else
        echo "ERROR: push failed"
      fi
    else
      echo "no diff — nothing to commit"
    fi
  else
    echo "ERROR: scraper failed"
  fi
} >>"$LOG" 2>&1
# Keep the log bounded.
tail -n 500 "$LOG" > "$LOG.tmp" 2>/dev/null && mv "$LOG.tmp" "$LOG"
