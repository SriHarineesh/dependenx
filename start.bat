@echo off
REM One-command local start for Windows: installs, builds the UI, runs on :8000.
cd /d "%~dp0"
if not exist backend\.venv py -m venv backend\.venv
backend\.venv\Scripts\pip install -q -r backend\requirements-dev.txt
if not exist frontend\dist\index.html (cd frontend && call npm install && call npm run build && cd ..)
echo DependenX on http://localhost:8000
cd backend
.venv\Scripts\uvicorn app.main:app --port 8000
