@echo off
rem Precedent passive collector: refreshes the local FRED snapshot. Run daily by Windows Task Scheduler.
cd /d "%~dp0.."
".venv\Scripts\python.exe" -m passive.collect >> "data\collector.log" 2>&1
