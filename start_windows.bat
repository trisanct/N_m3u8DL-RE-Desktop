@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  set "PY=python"
) else (
  set "PY=py -3"
)
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -c "import PySide6" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" re_gui.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Could not start Qt GUI. Install Python 3.10+ and check the error above.
echo The Tkinter fallback is available via start_compat_windows.bat.
pause
exit /b 1
