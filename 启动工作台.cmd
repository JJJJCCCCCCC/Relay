@echo off
cd /d "%~dp0"
title Relay - Keep this window open
echo Keep this window open while using Relay. Press Ctrl+C to stop.
where py >nul 2>nul
if errorlevel 1 (
  python -m relay.web --port 8765 --open
) else (
  py -3 -m relay.web --port 8765 --open
)
if errorlevel 1 pause
