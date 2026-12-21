#!/bin/bash
# Make a clip for every topic in topics.txt, unattended. Keeps the Mac awake; safe to rerun (finished clips are skipped).
cd "$(dirname "$0")"
mkdir -p jobs
echo "batch started $(date)" >> jobs/batch.log
# second pass retries whatever failed in the first
for pass in 1 2; do
  caffeinate -is uv run clipforge batch topics.txt "$@" 2>&1 | tee -a jobs/batch.log
done
