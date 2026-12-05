@echo off
setlocal EnableExtensions
title Sistema PLAFT - Instalar como servicio de Windows
cd /d "%~dp0.."

echo ============================================================
echo   PLAFT - Instalacion como servicio de Windows
echo   Requiere ejecutar como Administrador
echo ============================================================
echo.

REM --- Verificar privilegios de administrador ---
net session >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Este script debe ejecutarse como Administrador.
    echo   Haga clic derecho y elija "Ejecutar como administrador".
    goto fallo
)

REM --- Verificar entorno virtual ---
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] No se encontro el entorno virtual .venv
    echo   Ejecute primero iniciar.bat
    goto fallo
)
set "VPY=%CD%\.venv\Scripts\python.exe"

REM --- Verificar configuracion ---
if not exist ".env" if not exist ".env.enc" (
    echo [ERROR] No se encontro .env ni .env.enc
    echo   Copie .env.example a .env y configure las variables.
    goto fallo
)

echo [1/5] Instalando dependencias...
"%VPY%" -m pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo [ERROR] No se pudieron instalar las dependencias.
    goto fallo
)

REM --- Verificar pywin32 ---
echo [2/5] Verificando pywin32...
"%VPY%" -c "import win32service, win32event, servicemanager" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] pywin32 no esta disponible.
    echo   Ejecute manualmente: pip install pywin32^>=306
    goto fallo
)

echo [3/5] Aplicando migraciones...
"%VPY%" manage.py migrate --noinput
if errorlevel 1 (
    echo [ERROR] Fallo migrate. Verifique la configuracion de BD en .env
    goto fallo
)

echo [4/5] Recopilando archivos estaticos...
"%VPY%" manage.py collectstatic --noinput --clear 2>nul

echo [5/5] Registrando e iniciando servicio de Windows...

REM Registrar el servicio
"%VPY%" tools\plaft_servicio.py install
if errorlevel 1 (
    echo [ERROR] No se pudo registrar el servicio.
    goto fallo
)

REM Iniciar y esperar
"%VPY%" tools\plaft_servicio.py start
timeout /t 4 /nobreak >nul

REM Verificar estado real (sc start puede reportar timeout aunque el servicio arranque bien)
sc query PLAFT | findstr /i "RUNNING" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] El servicio no esta corriendo.
    echo   Pruebe en primer plano para ver el error:
    echo     "%VPY%" tools\plaft_servicio.py debug
    goto fallo
)

echo.
echo ============================================================
echo   Servicio PLAFT instalado y en ejecucion.
echo   URL: http://localhost:8080
echo.
echo   Para gestionar el servicio:
echo     Iniciar:     %VPY% tools\plaft_servicio.py start
echo     Detener:     %VPY% tools\plaft_servicio.py stop
echo     Estado:      %VPY% tools\plaft_servicio.py status
echo     Desinstalar: tools\desinstalar_servicio.bat
echo     Depurar:     %VPY% tools\plaft_servicio.py debug
echo ============================================================
pause
exit /b 0

:fallo
echo.
echo ============================================================
echo   No se pudo completar la instalacion.
echo ============================================================
pause
exit /b 1
