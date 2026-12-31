@echo off
cd /d "%~dp0"
set CASEBENCH_DOCKER=0
if "%1"=="docker" set CASEBENCH_DOCKER=1
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
if not exist .venv\Scripts\python.exe goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
start "" http://127.0.0.1:8000
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1
exit /b
:fail
echo Check Python 3.12 and internet access.
pause
