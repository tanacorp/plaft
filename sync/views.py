"""
API REST de sincronización PLAFT.

Endpoints (solo accesibles cuando PLAFT_NODO=SERVER):
    GET  /api/sync/pull/   -> devuelve listas de vigilancia y parámetros TC actualizados
    POST /api/sync/push/   -> recibe clientes, operaciones, alertas e inusuales de una sala
    GET  /api/sync/estado/ -> estado de la última sync de la sala autenticada
"""
import json
import logging

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.utils import timezone

from .auth import api_key_requerida
from .upsert import upsert_cliente, upsert_operacion, upsert_alerta, upsert_inusual

log = logging.getLogger("plaft")


# ── Pull: el servidor entrega datos maestros a la sala ─────────────────────

@csrf_exempt
@require_http_methods(["GET"])
@api_key_requerida
def pull(request):
    """
    La sala descarga antes de subir sus operaciones:
    - Listas de vigilancia activas (para verificación offline)
    - Parámetros mensuales (TC y umbrales)
    """
    from core.models import ListaVigilancia, ParametroMensual

    listas = list(
        ListaVigilancia.objects.filter(activo=True).values(
            "uuid", "tipo_lista", "nombre", "numero_documento", "nacionalidad", "referencia"
        )
    )

    parametros = list(
        ParametroMensual.objects.order_by("-periodo")[:3].values(
            "uuid", "periodo", "tipo_cambio_promedio",
            "umbral_usd", "umbral_interno_pen", "umbral_supervisor_pen",
        )
    )

    # Serializar fechas
    for p in parametros:
        p["periodo"] = p["periodo"].isoformat()

    return JsonResponse({
        "ok": True,
        "listas": listas,
        "parametros": parametros,
        "servidor_hora": timezone.now().isoformat(),
    })


# ── Push: la sala sube sus operaciones del día ─────────────────────────────

@csrf_exempt
@require_http_methods(["POST"])
@api_key_requerida
def push(request):
    """
    Recibe el payload de la sala con:
    - clientes: lista de fichas nuevas o modificadas
    - operaciones: RO del día
    - alertas: alertas generadas
    - inusuales: reportes de operaciones inusuales
    """
    sala_sync = request.sala_sync
    sala = sala_sync.sala

    try:
        payload = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "JSON inválido."}, status=400)

    resumen = {"clientes": 0, "operaciones": 0, "alertas": 0, "inusuales": 0, "errores": []}

    # Clientes
    for item in payload.get("clientes", []):
        try:
            upsert_cliente(item)
            resumen["clientes"] += 1
        except Exception as exc:
            msg = f"Cliente uuid={item.get('uuid')}: {exc}"
            resumen["errores"].append(msg)
            log.warning("sync.push %s — %s", sala.nombre, msg)

    # Operaciones
    for item in payload.get("operaciones", []):
        try:
            upsert_operacion(item, sala)
            resumen["operaciones"] += 1
        except Exception as exc:
            msg = f"Operacion uuid={item.get('uuid')}: {exc}"
            resumen["errores"].append(msg)
            log.warning("sync.push %s — %s", sala.nombre, msg)

    # Alertas
    for item in payload.get("alertas", []):
        try:
            upsert_alerta(item)
            resumen["alertas"] += 1
        except Exception as exc:
            msg = f"Alerta uuid={item.get('uuid')}: {exc}"
            resumen["errores"].append(msg)
            log.warning("sync.push %s — %s", sala.nombre, msg)

    # Inusuales
    for item in payload.get("inusuales", []):
        try:
            upsert_inusual(item, sala)
            resumen["inusuales"] += 1
        except Exception as exc:
            msg = f"Inusual uuid={item.get('uuid')}: {exc}"
            resumen["errores"].append(msg)
            log.warning("sync.push %s — %s", sala.nombre, msg)

    if resumen["errores"]:
        sala_sync.registrar_error("; ".join(resumen["errores"][:5]))
    else:
        sala_sync.registrar_sync_ok()

    log.info(
        "sync.push OK sala=%s clientes=%d ops=%d alertas=%d inusuales=%d errores=%d",
        sala.nombre, resumen["clientes"], resumen["operaciones"],
        resumen["alertas"], resumen["inusuales"], len(resumen["errores"])
    )

    return JsonResponse({"ok": True, "resumen": resumen})


# ── Estado ─────────────────────────────────────────────────────────────────

@csrf_exempt
@require_http_methods(["GET"])
@api_key_requerida
def estado(request):
    sala_sync = request.sala_sync
    return JsonResponse({
        "ok": True,
        "sala": sala_sync.sala.nombre,
        "ultima_sync": sala_sync.ultima_sync.isoformat() if sala_sync.ultima_sync else None,
        "ultimo_error": sala_sync.ultimo_error or None,
    })
