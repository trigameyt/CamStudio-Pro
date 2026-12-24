@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Installe les dependances de la V2 avant de lancer ce script.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "app.py"
