@echo off
setlocal
cd /d "%~dp0"
if not exist requirements.txt goto extract
if not exist library.json goto extract
if not exist workspace.js goto extract
set CASEBENCH_DOCKER=0
if /i "%~1"=="docker" set CASEBENCH_DOCKER=1
set "PYEXE=.venv\Scripts\python.exe"
if exist "%PYEXE%" goto setup
for %%V in (3.12 3.13 3.11 3.14) do (
    py -%%V -V >nul 2>&1
    if not errorlevel 1 (
        echo Creating environment with Python %%V...
        py -%%V -m venv .venv || goto fail
        goto setup
    )
)
echo No compatible Python launcher found. Check py -0p
goto fail
:setup
"%PYEXE%" -V || goto fail
"%PYEXE%" -m pip install -r requirements.txt || goto fail
if /i "%~1"=="check" (
    "%PYEXE%" -m unittest -v || goto fail
    exit /b 0
)
echo Open http://127.0.0.1:8000 once the server starts.
start "" http://127.0.0.1:8000
"%PYEXE%" -m uvicorn app:app --host 127.0.0.1 || goto fail
exit /b 0
:fail
echo Casebench startup failed. See the error above.
if /i "%~1"=="check" exit /b 1
pause
exit /b 1

:extract
echo Project files are missing. Extract the entire ZIP to a normal folder first.
echo Then open Start.cmd inside the extracted casebench folder.
pause
exit /b 1
