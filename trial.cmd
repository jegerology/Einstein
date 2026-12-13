@echo off
setlocal
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3.11 or newer with Tk is required. No installation is performed.
  exit /b 1
)
if "%~1"=="" (
  py -3 "%~dp0einstein_trial.py" --choose-workspace
) else (
  py -3 "%~dp0einstein_trial.py" %*
)
exit /b %errorlevel%
