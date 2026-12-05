#!/usr/bin/env bash
# Desinstala el servicio systemd de PLAFT (requiere root)
set -euo pipefail

SERVICIO="plaft"
UNIT="/etc/systemd/system/${SERVICIO}.service"

if [[ $EUID -ne 0 ]]; then
    echo "[ERROR] Ejecute como root: sudo $0"
    exit 1
fi

echo "Deteniendo y eliminando el servicio '$SERVICIO'..."
systemctl stop    "$SERVICIO" 2>/dev/null || true
systemctl disable "$SERVICIO" 2>/dev/null || true
rm -f "$UNIT"
systemctl daemon-reload

echo ""
echo "Servicio eliminado. Los datos y la base de datos no fueron modificados."
