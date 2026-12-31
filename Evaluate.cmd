@echo off
cd /d "%~dp0"
docker build -t casebench-worker:local . || goto fail
call Start.cmd docker
exit /b
:fail
echo Start Docker Desktop with Linux containers and try again.
pause
