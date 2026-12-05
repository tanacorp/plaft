@echo off
setlocal EnableExtensions
title Sistema PLAFT - Instalacion y arranque
cd /d "%~dp0"

echo ============================================================
echo   SISTEMA PLAFT - Instalacion y arranque
echo   No haga clic dentro de esta ventana mientras trabaja:
echo   Windows pausa el proceso ^(titulo "Seleccionar"^). Si ocurre, pulse Esc.
echo ============================================================
echo.

REM ---------------------------------------------------------------
REM 0. Ubicar el proyecto (carpeta donde esta manage.py)
REM ---------------------------------------------------------------
if exist "manage.py" goto proyecto_ok
if exist "plaft_gaming\manage.py" (
    cd /d "%~dp0plaft_gaming"
    goto proyecto_ok
)
echo [ERROR] No se encuentra manage.py en:
echo         %CD%
echo.
echo Copie iniciar.bat DENTRO de la carpeta del proyecto,
echo la misma donde estan manage.py y requirements.txt.
goto fallo

:proyecto_ok
echo Carpeta del proyecto: %CD%
if not exist "requirements.txt" (
    echo [ERROR] Falta requirements.txt en la carpeta del proyecto.
    goto fallo
)

REM ---------------------------------------------------------------
REM 1. Detectar Python real (evita el acceso directo de Microsoft Store)
REM ---------------------------------------------------------------
echo.
echo [1/6] Buscando Python...
set "PY="
py -3 --version >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if defined PY goto python_ok
python --version >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto python_ok
echo [ERROR] Python no esta instalado o no esta en el PATH.
echo   1. Descargue Python 3.12 desde https://www.python.org/downloads/
echo   2. En el instalador marque "Add python.exe to PATH"
echo   3. Cierre esta ventana y vuelva a ejecutar iniciar.bat
goto fallo

:python_ok
%PY% --version
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
    echo [ERROR] Se requiere Python 3.10 o superior.
    goto fallo
)

REM ---------------------------------------------------------------
REM 2. Entorno virtual
REM ---------------------------------------------------------------
echo.
echo [2/6] Entorno virtual .venv
if exist ".venv\Scripts\python.exe" (
    echo       Ya existe, se reutiliza.
    goto venv_ok
)
%PY% -m venv .venv
if errorlevel 1 (
    echo [ERROR] No se pudo crear el entorno virtual.
    goto fallo
)
echo       Creado.
:venv_ok
set "VPY=%CD%\.venv\Scripts\python.exe"

REM ---------------------------------------------------------------
REM 3. Librerias
REM ---------------------------------------------------------------
echo.
echo [3/6] Instalando librerias (la primera vez tarda unos minutos)...
"%VPY%" -m pip install --upgrade pip
"%VPY%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Fallo la instalacion de librerias. Revise su conexion a internet
    echo         o si un proxy/antivirus bloquea pip.
    goto fallo
)

REM ---------------------------------------------------------------
REM 4. Archivo de configuracion .env
REM ---------------------------------------------------------------
echo.
echo [4/6] Configuracion .env
if exist ".env" (
    echo       Ya existe, se reutiliza.
    goto env_ok
)
copy /y ".env.example" ".env" >nul
"%VPY%" -c "import re,secrets,pathlib; p=pathlib.Path('.env'); t=p.read_text(encoding='utf-8'); p.write_text(re.sub(r'(?m)^DJANGO_SECRET_KEY=.*', 'DJANGO_SECRET_KEY=' + secrets.token_urlsafe(50), t), encoding='utf-8')"
echo       Creado en modo SQLite de pruebas.
echo       Para PostgreSQL, descomente los parametros POSTGRES_ en .env
:env_ok

REM ---------------------------------------------------------------
REM 5. Base de datos
REM ---------------------------------------------------------------
echo.
echo [5/6] Base de datos
echo       Verificando configuracion de Django...
"%VPY%" tools\diagnostico_bd.py
if errorlevel 1 goto fallo

findstr /i /r /c:"^DB_ENGINE=postgres" ".env" >nul 2>&1
if errorlevel 1 goto modo_sqlite

echo       Modo PostgreSQL: conectando al servidor indicado en .env
"%VPY%" manage.py migrate --noinput
if errorlevel 1 (
    echo.
    echo [ERROR] No se pudo conectar a PostgreSQL. Verifique:
    echo   - Que el servidor PostgreSQL este encendido y acepte conexiones
    echo     desde este equipo: listen_addresses y pg_hba.conf
    echo   - Que POSTGRES_HOST, PORT, DB, USER y PASSWORD en .env sean correctos
    echo   - Que exista la base y el usuario, por ejemplo:
    echo       CREATE USER plaft WITH PASSWORD 'plaft' CREATEDB;
    echo       CREATE DATABASE plaft_gaming OWNER plaft;
    echo   - O comente DB_ENGINE=postgres en .env para volver a SQLite.
    goto fallo
)
goto bd_ok

:modo_sqlite
echo       Modo SQLite de pruebas: se crea el archivo db.sqlite3
"%VPY%" manage.py migrate --noinput
if errorlevel 1 (
    echo [ERROR] No se pudieron crear las tablas en SQLite.
    goto fallo
)
:bd_ok

if /i "%~1"=="--demo" (
    echo       Cargando datos de demostracion...
    "%VPY%" manage.py seed_demo
)

"%VPY%" manage.py shell -c "import sys; from core.models import Usuario; sys.exit(0 if Usuario.objects.filter(is_superuser=True).exists() else 1)" >nul 2>&1
if not errorlevel 1 goto admin_ok
echo.
echo       No existe un administrador. Creelo ahora:
"%VPY%" manage.py createsuperuser
:admin_ok

REM ---------------------------------------------------------------
REM 6. Ejecutar
REM ---------------------------------------------------------------
echo.
echo [6/6] Sistema en http://127.0.0.1:8081   (Ctrl+C para detener)
echo.
start "" "http://127.0.0.1:8081"
"%VPY%" manage.py runserver 127.0.0.1:8081
echo.
echo El servidor se detuvo.
pause
exit /b 0

:fallo
echo.
echo ============================================================
echo   No se pudo completar. Lea el mensaje de arriba.
echo ============================================================
pause
exit /b 1
