@echo off
rem Double-click this file to open the program in your browser.
rem The first start sets it up in this folder and needs an internet connection.
cd /d "%~dp0"
if not exist "pyproject.toml" (
  echo Some files are missing. Unzip the whole folder first, then start again.
  goto end
)
if exist ".venv\ready" goto open
echo Setting up. This takes a minute or two and happens only once.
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

rem Run the code in this folder, also after a newer version was unzipped over it.
:open
set "PYTHONPATH=src"
".venv\Scripts\python" -m lca app %*

:end
if not defined LCA_QUIET pause
