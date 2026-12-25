#!/bin/bash
# Make a clip for every topic in topics.txt, unattended. Keeps a Mac awake; safe to rerun (finished clips are skipped).
cd "$(dirname "$0")/.."
mkdir -p library
echo "batch started $(date)" >> library/batch.log
# second pass retries whatever failed in the first
awake=$(command -v caffeinate >/dev/null && echo "caffeinate -is")
for pass in 1 2; do
  $awake uv run struffle batch topics.txt "$@" 2>&1 | tee -a library/batch.log
done
