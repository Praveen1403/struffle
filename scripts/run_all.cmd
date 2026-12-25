@echo off
rem Make a clip for every topic in topics.txt. Safe to rerun: finished clips are skipped. The second pass retries what failed.
cd /d "%~dp0.."
for %%i in (1 2) do uv run struffle batch topics.txt %*
