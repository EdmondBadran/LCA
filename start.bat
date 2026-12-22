@echo off
rem Double-click this file to calculate the laptop study, or drop another study folder on it.
rem The first start sets the program up in this folder and needs an internet connection.
cd /d "%~dp0"
set "STUDY=%~1"
if "%STUDY%"=="" set "STUDY=studies\laptop"
for %%I in ("%STUDY%") do set "NAME=%%~nxI"

if exist ".venv\ready" goto calculate
echo Setting up. This takes about a minute and happens only once.
py -3 -m venv .venv 2>nul || python -m venv .venv
if errorlevel 1 (
  echo Python is missing. Install version 3.10 or newer from https://www.python.org/downloads/
  goto end
)
".venv\Scripts\python" -m pip install --quiet --disable-pip-version-check .
if errorlevel 1 (
  echo The set-up did not finish. Check the internet connection and that Python is 3.10 or newer.
  goto end
)
echo ok> ".venv\ready"

:calculate
".venv\Scripts\python" -m lca run "%STUDY%" || goto end
".venv\Scripts\python" -m lca excel "%STUDY%" || goto end
".venv\Scripts\python" -m lca report "%STUDY%" || goto end
if not defined LCA_QUIET start "" "out\%NAME%\report.html"

:end
if not defined LCA_QUIET pause
