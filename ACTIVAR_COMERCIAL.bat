@echo off
setlocal
cd /d "%~dp0"
title Activar portal Golden Tips V11
where py >nul 2>nul
if errorlevel 1 (
    python ACTIVAR_COMERCIAL.py
) else (
    py -3 ACTIVAR_COMERCIAL.py
)
if errorlevel 1 (
    echo No se pudo activar. Revisa que Python este instalado.
    pause
    exit /b 1
)
set GTA_BETA_CONFIGURED=1
call INICIAR.bat
