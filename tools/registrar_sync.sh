#!/usr/bin/env bash
# Registra la sincronizacion nocturna PLAFT via cron (Linux)
set -euo pipefail
cd "$(dirname "$0")/.."

DIR="$(pwd)"
VPY="$DIR/.venv/bin/python"
TAREA="PLAFT_Sincronizar"
HORA="23:00"

# --- Verificar entorno virtual ---
if [[ ! -f "$VPY" ]]; then
    echo "[ERROR] No se encontro .venv. Ejecute primero: bash tools/iniciar.sh"
    exit 1
fi

# --- Verificar configuracion de sync ---
TIENE_CONFIG=0
if [[ -f ".env" ]] && grep -qi "PLAFT_SYNC_URL" ".env"; then
    TIENE_CONFIG=1
fi
[[ -f ".env.enc" ]] && TIENE_CONFIG=1

if [[ $TIENE_CONFIG -eq 0 ]]; then
    echo "[AVISO] No se encontro PLAFT_SYNC_URL en .env"
    echo "  Configure las variables de sincronizacion:"
    echo "    PLAFT_NODO=SALA"
    echo "    PLAFT_SYNC_URL=https://plaft.tuempresa.com"
    echo "    PLAFT_SYNC_KEY=clave-api-de-esta-sala"
    exit 1
fi

echo "[1/2] Verificando dependencia requests..."
"$VPY" -c "import requests" 2>/dev/null || "$VPY" -m pip install "requests>=2.31" --quiet

echo "[2/2] Registrando cron job (diario a las $HORA)..."

# Eliminar entrada anterior si existe y agregar la nueva
CRON_CMD="0 23 * * * cd \"$DIR\" && \"$VPY\" manage.py sincronizar >> \"$DIR/logs/sync.log\" 2>&1  # $TAREA"
( crontab -l 2>/dev/null | grep -v "# $TAREA" ; echo "$CRON_CMD" ) | crontab -

mkdir -p logs

echo ""
echo "============================================================"
echo "  Tarea '$TAREA' registrada exitosamente."
echo "  Se ejecutara todos los dias a las $HORA."
echo ""
echo "  Para ejecutar manualmente:"
echo "    cd $DIR && $VPY manage.py sincronizar"
echo ""
echo "  Para ver el log:"
echo "    tail -f $DIR/logs/sync.log"
echo ""
echo "  Para desregistrar:"
echo "    crontab -e  (elimine la linea con # $TAREA)"
echo "============================================================"
