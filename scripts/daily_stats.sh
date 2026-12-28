#!/bin/bash
# Daily cron job: refresh statistics in index.html and conference deadlines in conferences.html,
# and push if either changed. Google Scholar is queried only on the 1st of each month.
# Installed in crontab (see README). Log: scripts/daily_stats.log (not committed).
set -u
REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO" || exit 1
echo "=== $(date '+%F %T')"
for i in 1 2 3 4 5; do git pull --rebase -q origin main && break; [ $i = 5 ] && { echo "pull failed"; exit 1; }; sleep 60; done
stats_args=()
[ "$(date +%d)" = 01 ] && stats_args=(--fetch)
/usr/bin/python3 -I scripts/update_stats.py "${stats_args[@]}"
/usr/bin/python3 -I scripts/update_conferences.py
msgs=()
if ! git diff --quiet -- index.html; then
  git add index.html scripts/scholar-cache.json
  msgs+=("Home: refresh Google Scholar statistics")
else
  # Numbers unchanged: drop the cache's new fetch date so the tree stays clean
  git checkout -q -- scripts/scholar-cache.json 2>/dev/null
fi
if ! git diff --quiet -- conferences.html; then
  git add conferences.html scripts/conferences-cache.json
  msgs+=("Conferences: refresh submission deadlines")
else
  git checkout -q -- scripts/conferences-cache.json 2>/dev/null
fi
if [ ${#msgs[@]} -gt 0 ]; then
  git commit -q -m "$(printf '%s; ' "${msgs[@]}" | sed 's/; $//')"
  # GitHub SSH auth occasionally fails; retry for up to ~10 minutes
  for i in 1 2 3 4 5 6 7 8 9 10; do
    if git push -q origin main 2>/dev/null; then echo "pushed (try $i)"; exit 0; fi
    sleep 60
  done
  echo "push failed; will go out with the next successful push"
else
  echo "no change"
fi
