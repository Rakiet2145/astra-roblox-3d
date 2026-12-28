@echo off
setlocal
where python.exe >nul 2>nul
if errorlevel 1 (
  py -3 "%~dp0scripts\local_runner.py" "%~f1"
) else (
  python "%~dp0scripts\local_runner.py" "%~f1"
)
set "rc=%errorlevel%"
pause
exit /b %rc%
