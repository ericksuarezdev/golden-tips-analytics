@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Ejecuta INICIAR.bat primero.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" COPIA_COMPLETA.py
pause
