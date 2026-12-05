@echo off
setlocal EnableExtensions
title Sistema PLAFT - Desinstalar servicio de Windows
cd /d "%~dp0.."

net session >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Ejecute como Administrador.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] No se encontro el entorno virtual .venv
    pause
    exit /b 1
)

echo Deteniendo y eliminando el servicio PLAFT...
".venv\Scripts\python.exe" tools\plaft_servicio.py stop
".venv\Scripts\python.exe" tools\plaft_servicio.py remove

echo.
echo Servicio eliminado. Los datos y la base de datos no fueron modificados.
pause
exit /b 0
