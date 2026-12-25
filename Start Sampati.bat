@echo off
title Sampati
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto run
echo First time on this PC. Setting up, this takes a while.
py -3.12 -m venv .venv || goto failed
".venv\Scripts\python.exe" -m pip install -e ".[dev,backend,vision]" || goto failed
:run
".venv\Scripts\python.exe" tools\panel.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Something went wrong. Read the lines above.
echo On a new PC install Python 3.12, Docker Desktop, Node 24 and pnpm 9 first.
pause
exit /b 1
