@echo off
setlocal
cd /d "%~dp0"
title Golden Tips Analytics - V11
echo.
echo ===============================================
echo           GOLDEN TIPS ANALYTICS V11
echo ===============================================
if not exist ".env" copy /y ".env.example" ".env" >nul
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
    if errorlevel 1 goto :fail
)
".venv\Scripts\python.exe" -c "import flask, requests, dotenv" >nul 2>nul
if errorlevel 1 (
    echo Instalando dependencias gratuitas. Espera...
    ".venv\Scripts\python.exe" -m pip install -r requirements-local.txt
    if errorlevel 1 goto :fail
)
echo.
echo Abre la direccion que aparece junto a Running on.
echo Para detener Golden Tips, cierra esta ventana o pulsa Ctrl+C.
set GOLDEN_OPEN_BROWSER=1
if not defined GTA_BETA_CONFIGURED ".venv\Scripts\python.exe" ACTIVAR_COMERCIAL.py
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" run.py
if errorlevel 1 goto :fail
pause
exit /b 0
:fail
echo.
echo No se pudo iniciar. Comprueba que Python 3.10 o superior este instalado
echo y que el puerto configurado en .env no este ocupado por otra version.
echo Copia los mensajes de error para diagnostico.
pause
exit /b 1
