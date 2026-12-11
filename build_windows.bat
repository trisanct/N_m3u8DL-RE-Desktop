@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (set "PY=python") else (set "PY=py -3")
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --windowed --name RE-Stream-Desk re_gui.py
if errorlevel 1 goto fail
if not exist "dist\RE-Stream-Desk\bin" mkdir "dist\RE-Stream-Desk\bin"
echo Built dist\RE-Stream-Desk\RE-Stream-Desk.exe
pause
exit /b 0
:fail
echo Build failed. Review the error above.
pause
exit /b 1
