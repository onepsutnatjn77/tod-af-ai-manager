@echo off
cd /d "%~dp0"
where pythonw >nul 2>&1 && start "" pythonw ai_manager.py && goto :eof
start "" "%LocalAppData%\Programs\Python\Python312\pythonw.exe" ai_manager.py
