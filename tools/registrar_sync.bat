@echo off
setlocal EnableExtensions
title PLAFT - Registrar tarea de sincronizacion nocturna
cd /d "%~dp0.."

echo ============================================================
echo   PLAFT - Sincronizacion nocturna con servidor central
echo   Registra una tarea en el Administrador de tareas de Windows
echo   Requiere ejecutar como Administrador
echo ============================================================
echo.

net session >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Ejecute como Administrador.
    pause & exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] No se encontro el entorno virtual .venv
    echo   Ejecute primero iniciar.bat
    pause & exit /b 1
)

REM ---------------------------------------------------------------
REM Verificar que PLAFT_SYNC_URL y PLAFT_SYNC_KEY esten en .env o .env.enc
REM ---------------------------------------------------------------
set "TIENE_CONFIG=0"
if exist ".env" (
    findstr /i "PLAFT_SYNC_URL" ".env" >nul 2>&1 && set "TIENE_CONFIG=1"
)
if exist ".env.enc" set "TIENE_CONFIG=1"

if "%TIENE_CONFIG%"=="0" (
    echo [AVISO] No se encontro PLAFT_SYNC_URL en .env
    echo   Configure las variables de sincronizacion antes de continuar:
    echo     PLAFT_NODO=SALA
    echo     PLAFT_SYNC_URL=https://plaft.tuempresa.com
    echo     PLAFT_SYNC_KEY=clave-api-de-esta-sala
    echo.
    echo   Luego vuelva a ejecutar este script.
    pause & exit /b 1
)

REM ---------------------------------------------------------------
REM Instalar requests si no esta instalado
REM ---------------------------------------------------------------
echo [1/2] Verificando dependencia requests...
".venv\Scripts\python.exe" -c "import requests" >nul 2>&1
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install requests>=2.31 --quiet
)

REM ---------------------------------------------------------------
REM Registrar tarea en el Administrador de tareas
REM ---------------------------------------------------------------
echo [2/2] Registrando tarea programada...

set "TAREA=PLAFT_Sincronizar"
set "VPY=%CD%\.venv\Scripts\python.exe"
set "CMD=%VPY% manage.py sincronizar"
set "DIR=%CD%"

REM Eliminar tarea anterior si existe
schtasks /delete /tn "%TAREA%" /f >nul 2>&1

REM Crear tarea: todos los dias a las 11:00 PM
schtasks /create ^
  /tn "%TAREA%" ^
  /tr "\"%VPY%\" \"%DIR%\manage.py\" sincronizar" ^
  /sc DAILY ^
  /st 23:00 ^
  /sd 01/01/2026 ^
  /ru SYSTEM ^
  /rl HIGHEST ^
  /f >nul 2>&1

if errorlevel 1 (
    echo [ERROR] No se pudo registrar la tarea. Intente con /ru "%USERNAME%" en lugar de SYSTEM.
    schtasks /create ^
      /tn "%TAREA%" ^
      /tr "\"%VPY%\" \"%DIR%\manage.py\" sincronizar" ^
      /sc DAILY ^
      /st 23:00 ^
      /ru "%USERNAME%" ^
      /f
    if errorlevel 1 goto fallo
)

echo.
echo ============================================================
echo   Tarea "%TAREA%" registrada exitosamente.
echo   Se ejecutara todos los dias a las 11:00 PM.
echo.
echo   Para ejecutar manualmente ahora:
echo     schtasks /run /tn "%TAREA%"
echo.
echo   Para ver el historial:
echo     Administrador de tareas ^> Biblioteca ^> %TAREA%
echo.
echo   Para desregistrar:
echo     schtasks /delete /tn "%TAREA%" /f
echo ============================================================
pause
exit /b 0

:fallo
echo.
echo [ERROR] No se pudo registrar la tarea automatica.
echo   Puede ejecutar la sincronizacion manualmente con:
echo     .venv\Scripts\python.exe manage.py sincronizar
pause
exit /b 1
