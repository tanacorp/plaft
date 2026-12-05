"""
Sincronización nocturna sala → servidor central.

Flujo:
  1. GET /api/sync/pull/  → descarga listas de vigilancia y parámetros TC
  2. POST /api/sync/push/ → sube clientes, operaciones, alertas e inusuales sin sincronizar

Uso:
    python manage.py sincronizar
    python manage.py sincronizar --solo-push   (omite el pull)
    python manage.py sincronizar --fecha 2026-11-01  (solo registros desde esa fecha)

Solo se ejecuta cuando PLAFT_NODO=SALA. En el servidor central no hace nada.
"""
import json
import logging
from datetime import date, datetime, timezone as dt_tz
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

log = logging.getLogger("plaft")


def _session():
    """Retorna una requests.Session con el header de autenticación."""
    import requests
    s = requests.Session()
    s.headers.update({
        "X-PLAFT-Key": settings.SYNC_API_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    s.timeout = 30
    return s


def _serializar(valor):
    """Convierte tipos no serializables a JSON."""
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return str(valor)
    return str(valor)


def _dump(obj: dict) -> str:
    return json.dumps(obj, default=_serializar, ensure_ascii=False)


# ── Pull ───────────────────────────────────────────────────────────────────

def ejecutar_pull(session, url_base: str, stdout) -> bool:
    from core.models import ListaVigilancia, ParametroMensual, TipoLista

    try:
        resp = session.get(f"{url_base}/api/sync/pull/")
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        stdout.write(f"  [ERROR] pull falló: {exc}")
        log.error("sync.pull error: %s", exc)
        return False

    # Actualizar listas de vigilancia
    listas = data.get("listas", [])
    nuevas = 0
    for item in listas:
        uid = item.get("uuid")
        if not uid:
            continue
        obj, creado = ListaVigilancia.objects.update_or_create(
            uuid=uid,
            defaults={
                "tipo_lista": item.get("tipo_lista", ""),
                "nombre": item.get("nombre", "")[:200],
                "numero_documento": item.get("numero_documento", "")[:30],
                "nacionalidad": item.get("nacionalidad", "")[:60],
                "referencia": item.get("referencia", "")[:120],
                "activo": True,
            }
        )
        if creado:
            nuevas += 1

    # Actualizar parámetros mensuales
    params = data.get("parametros", [])
    for item in params:
        uid = item.get("uuid")
        periodo_str = item.get("periodo", "")
        if not uid or not periodo_str:
            continue
        from core.models import ParametroMensual
        from django.contrib.auth import get_user_model
        User = get_user_model()
        superuser = User.objects.filter(is_superuser=True).first()
        periodo = date.fromisoformat(periodo_str)
        ParametroMensual.objects.update_or_create(
            uuid=uid,
            defaults={
                "periodo": periodo,
                "tipo_cambio_promedio": item.get("tipo_cambio_promedio", "3.8"),
                "umbral_usd": item.get("umbral_usd", "2500"),
                "umbral_interno_pen": item.get("umbral_interno_pen", "3000"),
                "umbral_supervisor_pen": item.get("umbral_supervisor_pen", "3000"),
                "registrado_por": superuser,
            }
        )

    stdout.write(f"  pull OK — {len(listas)} listas ({nuevas} nuevas), {len(params)} parámetros")
    return True


# ── Push ───────────────────────────────────────────────────────────────────

def _clientes_pendientes(desde=None):
    from clientes.models import Cliente
    qs = Cliente.objects.filter(sincronizado_en__isnull=True)
    if desde:
        qs = qs | Cliente.objects.filter(actualizado_en__date__gte=desde)
    return qs.distinct()


def _operaciones_pendientes(desde=None):
    from operaciones.models import Operacion
    qs = Operacion.objects.filter(sincronizado_en__isnull=True)
    if desde:
        qs = qs | Operacion.objects.filter(fecha_hora__date__gte=desde)
    return qs.distinct().select_related("cliente")


def _alertas_pendientes(desde=None):
    from operaciones.models import Alerta
    qs = Alerta.objects.filter(sincronizado_en__isnull=True)
    if desde:
        qs = qs | Alerta.objects.filter(creada_en__date__gte=desde)
    return qs.distinct().select_related("cliente")


def _inusuales_pendientes(desde=None):
    from operaciones.models import OperacionInusual
    qs = OperacionInusual.objects.filter(sincronizado_en__isnull=True)
    if desde:
        qs = qs | OperacionInusual.objects.filter(fecha_hora_deteccion__date__gte=desde)
    return qs.distinct().select_related("cliente")


def _serializar_cliente(c) -> dict:
    return {
        "uuid": str(c.uuid), "tipo_documento": c.tipo_documento,
        "numero_documento": c.numero_documento, "apellido_paterno": c.apellido_paterno,
        "apellido_materno": c.apellido_materno, "nombres": c.nombres,
        "fecha_nacimiento": c.fecha_nacimiento, "nacionalidad": c.nacionalidad,
        "es_residente": c.es_residente, "pais_residencia": c.pais_residencia,
        "estado_civil": c.estado_civil, "domicilio": c.domicilio,
        "distrito": c.distrito, "provincia": c.provincia, "departamento": c.departamento,
        "telefono": c.telefono, "correo": c.correo, "ocupacion": c.ocupacion,
        "rango_ingreso": c.rango_ingreso, "condicion_pep": c.condicion_pep,
        "investigado": c.investigado, "pais_alto_riesgo": c.pais_alto_riesgo,
        "riesgo_residual": c.riesgo_residual, "reforzado_manual": c.reforzado_manual,
        "bloqueado": c.bloqueado, "motivo_bloqueo": c.motivo_bloqueo,
        "autoriza_datos": c.autoriza_datos,
    }


def _serializar_operacion(op) -> dict:
    return {
        "uuid": str(op.uuid), "correlativo": op.correlativo,
        "tipo": op.tipo, "modalidad": op.modalidad,
        "fecha_hora": op.fecha_hora, "lugar": op.lugar,
        "cliente_uuid": str(op.cliente.uuid) if op.cliente_id else None,
        "cliente_nombre": op.cliente_nombre,
        "cliente_tipo_documento": op.cliente_tipo_documento,
        "cliente_numero_documento": op.cliente_numero_documento,
        "cliente_edad": op.cliente_edad, "cliente_nacionalidad": op.cliente_nacionalidad,
        "cliente_domicilio": op.cliente_domicilio,
        "condicion_pep": op.condicion_pep, "regimen": op.regimen,
        "monto": op.monto, "moneda": op.moneda,
        "tipo_cambio": op.tipo_cambio, "monto_pen": op.monto_pen,
        "medio_pago": op.medio_pago, "origen_fondos": op.origen_fondos,
        "acumulado_dia_pen": op.acumulado_dia_pen,
        "supera_umbral_interno": op.supera_umbral_interno,
        "supera_umbral_normativo": op.supera_umbral_normativo,
        "estado": op.estado, "observacion": op.observacion,
        "contingencia": op.contingencia,
        "conservar_hasta": op.conservar_hasta,
    }


def _serializar_alerta(a) -> dict:
    return {
        "uuid": str(a.uuid), "tipo": a.tipo, "criticidad": a.criticidad,
        "descripcion": a.descripcion, "estado": a.estado,
        "cliente_uuid": str(a.cliente.uuid) if a.cliente_id else None,
        "creada_en": a.creada_en,
    }


def _serializar_inusual(i) -> dict:
    return {
        "uuid": str(i.uuid), "codigo": i.codigo,
        "fecha_hora_deteccion": i.fecha_hora_deteccion,
        "detectado_por": i.detectado_por, "cargo_detector": i.cargo_detector,
        "cliente_uuid": str(i.cliente.uuid) if i.cliente_id else None,
        "cliente_no_identificado": i.cliente_no_identificado,
        "tipo_operacion": i.tipo_operacion, "monto": i.monto, "moneda": i.moneda,
        "descripcion_hechos": i.descripcion_hechos,
        "senales_alerta": i.senales_alerta, "conclusion": i.conclusion,
        "conservar_hasta": i.conservar_hasta,
    }


def ejecutar_push(session, url_base: str, desde, stdout) -> bool:
    clientes = list(_clientes_pendientes(desde))
    operaciones = list(_operaciones_pendientes(desde))
    alertas = list(_alertas_pendientes(desde))
    inusuales = list(_inusuales_pendientes(desde))

    stdout.write(
        f"  pendientes → clientes:{len(clientes)} ops:{len(operaciones)} "
        f"alertas:{len(alertas)} inusuales:{len(inusuales)}"
    )

    if not any([clientes, operaciones, alertas, inusuales]):
        stdout.write("  sin datos pendientes, nada que enviar.")
        return True

    payload = {
        "clientes": [_serializar_cliente(c) for c in clientes],
        "operaciones": [_serializar_operacion(op) for op in operaciones],
        "alertas": [_serializar_alerta(a) for a in alertas],
        "inusuales": [_serializar_inusual(i) for i in inusuales],
    }

    try:
        resp = session.post(f"{url_base}/api/sync/push/", data=_dump(payload))
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        stdout.write(f"  [ERROR] push falló: {exc}")
        log.error("sync.push error: %s", exc)
        return False

    resumen = data.get("resumen", {})
    errores = resumen.get("errores", [])

    # Marcar como sincronizados solo los que el servidor aceptó
    ahora = timezone.now()
    if resumen.get("clientes", 0):
        from clientes.models import Cliente
        Cliente.objects.filter(pk__in=[c.pk for c in clientes]).update(sincronizado_en=ahora)
    if resumen.get("operaciones", 0):
        from operaciones.models import Operacion
        Operacion.objects.filter(pk__in=[op.pk for op in operaciones]).update(sincronizado_en=ahora)
    if resumen.get("alertas", 0):
        from operaciones.models import Alerta
        Alerta.objects.filter(pk__in=[a.pk for a in alertas]).update(sincronizado_en=ahora)
    if resumen.get("inusuales", 0):
        from operaciones.models import OperacionInusual
        OperacionInusual.objects.filter(pk__in=[i.pk for i in inusuales]).update(sincronizado_en=ahora)

    stdout.write(
        f"  push OK — clientes:{resumen.get('clientes',0)} "
        f"ops:{resumen.get('operaciones',0)} "
        f"alertas:{resumen.get('alertas',0)} "
        f"inusuales:{resumen.get('inusuales',0)}"
    )
    if errores:
        stdout.write(f"  [AVISO] {len(errores)} errores parciales:")
        for e in errores[:5]:
            stdout.write(f"    - {e}")

    return len(errores) == 0


# ── Notificación por email ─────────────────────────────────────────────────

def _notificar_fallo(detalle: str):
    try:
        from core.models import enviar_notificacion_email
        enviar_notificacion_email(
            asunto="Fallo en sincronización nocturna",
            cuerpo=(
                f"La sincronización automática de esta sala falló.\n\n"
                f"Detalle:\n{detalle}\n\n"
                f"Hora: {timezone.now():%d/%m/%Y %H:%M:%S}\n"
                f"Sala: {settings.EMPRESA_NOMBRE}\n\n"
                f"Acción requerida: verifique la conexión con el servidor central "
                f"y ejecute manualmente:  python manage.py sincronizar"
            ),
        )
    except Exception:
        pass


# ── Comando ────────────────────────────────────────────────────────────────

class Command(BaseCommand):
    help = "Sincroniza esta sala con el servidor central (pull listas + push operaciones)."

    def add_arguments(self, parser):
        parser.add_argument("--solo-push", action="store_true",
                            help="Omite el pull de listas y parámetros.")
        parser.add_argument("--fecha", type=str, default=None,
                            help="Sincronizar registros desde esta fecha (YYYY-MM-DD).")

    def handle(self, *args, **opts):
        if not settings.IS_SALA:
            self.stdout.write(self.style.WARNING(
                "Este nodo es el servidor central (PLAFT_NODO=SERVER). "
                "El comando sincronizar solo se ejecuta en las salas."
            ))
            return

        url = settings.SYNC_SERVER_URL
        key = settings.SYNC_API_KEY

        if not url or not key:
            self.stderr.write(
                "[ERROR] PLAFT_SYNC_URL y PLAFT_SYNC_KEY deben estar configurados en .env"
            )
            return

        desde = None
        if opts.get("fecha"):
            try:
                desde = date.fromisoformat(opts["fecha"])
            except ValueError:
                self.stderr.write(f"[ERROR] Fecha inválida: {opts['fecha']}. Use YYYY-MM-DD.")
                return

        self.stdout.write(f"Iniciando sincronización → {url}")
        errores = []

        try:
            import requests
        except ImportError:
            self.stderr.write("[ERROR] Instale requests: pip install requests")
            return

        session = _session()

        # 1. Pull
        if not opts.get("solo_push"):
            self.stdout.write("1/2 Pull (listas y parámetros)...")
            if not ejecutar_pull(session, url, self.stdout):
                errores.append("pull falló")

        # 2. Push
        self.stdout.write("2/2 Push (operaciones pendientes)...")
        if not ejecutar_push(session, url, desde, self.stdout):
            errores.append("push con errores parciales")

        if errores:
            msg = "; ".join(errores)
            self.stderr.write(self.style.ERROR(f"Sincronización completada con errores: {msg}"))
            log.error("sync completada con errores: %s", msg)
            _notificar_fallo(msg)
        else:
            self.stdout.write(self.style.SUCCESS("Sincronización completada exitosamente."))
            log.info("sync completada OK sala=%s", settings.EMPRESA_NOMBRE)
