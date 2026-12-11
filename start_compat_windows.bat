@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (python re_gui_tk.py) else (py -3 re_gui_tk.py)
if errorlevel 1 pause
