#!/usr/bin/env bash
set -e

# Ubicar el directorio del script
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

echo "============================================================"
echo "  SISTEMA PLAFT - Instalación y arranque (Puerto 8081)"
echo "============================================================"
echo ""

# 1. Verificar Python 3
if ! command -v python3 &> /dev/null; then
    echo "[ERROR] python3 no está instalado o no se encuentra en el PATH."
    exit 1
fi

# 2. Entorno virtual
if [ ! -f ".venv/bin/python" ] && [ ! -f ".venv/Scripts/python.exe" ]; then
    echo "[1/4] Creando entorno virtual .venv..."
    python3 -m venv .venv
else
    echo "[1/4] Entorno virtual .venv existente."
fi

# Detectar binario de Python en venv (Linux/Mac o Git Bash en Windows)
if [ -f ".venv/bin/python" ]; then
    VPY=".venv/bin/python"
elif [ -f ".venv/Scripts/python" ]; then
    VPY=".venv/Scripts/python"
else
    VPY=".venv/Scripts/python.exe"
fi

# 3. Dependencias
echo "[2/4] Verificando dependencias..."
"$VPY" -m pip install --upgrade pip -q
"$VPY" -m pip install -r requirements.txt -q

# 4. Archivo .env
if [ ! -f ".env" ]; then
    echo "[3/4] Creando archivo .env desde .env.example..."
    cp .env.example .env
    "$VPY" -c "import re,secrets,pathlib; p=pathlib.Path('.env'); t=p.read_text(encoding='utf-8'); p.write_text(re.sub(r'(?m)^DJANGO_SECRET_KEY=.*', 'DJANGO_SECRET_KEY=' + secrets.token_urlsafe(50), t), encoding='utf-8')"
else
    echo "[3/4] Archivo .env existente."
fi

# 5. Migraciones
echo "[4/4] Aplicando migraciones de base de datos..."
"$VPY" manage.py migrate --noinput

echo ""
echo "============================================================"
echo "  Sistema iniciado en http://127.0.0.1:8081"
echo "  Presione Ctrl+C para detener el servidor"
echo "============================================================"
echo ""

# Intentar abrir el navegador según el SO
if command -v xdg-open &> /dev/null; then
    xdg-open "http://127.0.0.1:8081" &> /dev/null &
elif command -v open &> /dev/null; then
    open "http://127.0.0.1:8081" &> /dev/null &
elif command -v start &> /dev/null; then
    start "http://127.0.0.1:8081" &> /dev/null &
fi

exec "$VPY" manage.py runserver 127.0.0.1:8081
