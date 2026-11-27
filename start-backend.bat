@echo off
cd /d "%~dp0"
echo [FlashSave] Starting backend using .env configuration
.venv\Scripts\python -m backend.run
pause
