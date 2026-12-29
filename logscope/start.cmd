@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (
    python -m venv .venv
  ) else (
    py -3.12 -m venv .venv
  )
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --no-index --find-links=wheels -r requirements.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" main.py %*
if errorlevel 1 goto fail
exit /b 0
:fail
echo Check Python 3.12 x64 and the error above.
pause
exit /b 1
