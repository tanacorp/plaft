#!/usr/bin/env bash
# Instala PLAFT como servicio systemd (Linux, requiere root)
set -euo pipefail
cd "$(dirname "$0")/.."

SERVICIO="plaft"
PUERTO=8080
DIR="$(pwd)"
VPY="$DIR/.venv/bin/python"
UNIT="/etc/systemd/system/${SERVICIO}.service"

# --- Verificar root ---
if [[ $EUID -ne 0 ]]; then
    echo "[ERROR] Ejecute como root: sudo $0"
    exit 1
fi

# --- Verificar entorno virtual ---
if [[ ! -f "$VPY" ]]; then
    echo "[ERROR] No se encontro .venv. Ejecute primero: bash tools/iniciar.sh"
    exit 1
fi

# --- Verificar .env ---
if [[ ! -f ".env" && ! -f ".env.enc" ]]; then
    echo "[ERROR] No se encontro .env ni .env.enc. Configure las variables de entorno."
    exit 1
fi

echo "[1/3] Instalando dependencias..."
"$VPY" -m pip install waitress>=3.0 --quiet

echo "[2/3] Aplicando migraciones y collectstatic..."
"$VPY" manage.py migrate --noinput
"$VPY" manage.py collectstatic --noinput --clear 2>/dev/null || true

echo "[3/3] Registrando servicio systemd..."
mkdir -p logs

cat > "$UNIT" <<EOF
[Unit]
Description=Sistema PLAFT - Corporacion Gaming (Res. SBS N 01015-2026)
After=network.target postgresql.service
Wants=postgresql.service

[Service]
Type=simple
WorkingDirectory=$DIR
ExecStart=$VPY serve.py --port $PUERTO
Restart=on-failure
RestartSec=5
StandardOutput=append:$DIR/logs/servicio.log
StandardError=append:$DIR/logs/servicio_error.log

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable "$SERVICIO"
systemctl restart "$SERVICIO"

echo ""
echo "============================================================"
echo "  Servicio '$SERVICIO' instalado y en ejecucion."
echo "  URL: http://localhost:$PUERTO"
echo ""
echo "  Para gestionar el servicio:"
echo "    systemctl status $SERVICIO"
echo "    systemctl stop   $SERVICIO"
echo "    journalctl -u $SERVICIO -f"
echo "  Para desinstalar: sudo bash tools/desinstalar_servicio.sh"
echo "============================================================"
