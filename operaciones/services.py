"""
Servicios del Registro de Operaciones.

Concentran el procedimiento de caja del Art. 22 para que vistas, admin y
comandos apliquen siempre las mismas reglas.
"""
import logging
import unicodedata
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from clientes.models import Cliente
from core import reglas
from core.models import ListaVigilancia, ParametroMensual, Rol

from .models import (Alerta, Criticidad, EstadoOperacion, Operacion, TipoAlerta,
                     TipoOperacion)

log = logging.getLogger("plaft")

ESTADOS_VIGENTES = [EstadoOperacion.REGISTRADA, EstadoOperacion.PENDIENTE]


# --- Utilidades ------------------------------------------------------------

def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return " ".join(texto.upper().replace(",", " ").split())


def parametro_vigente(fecha) -> ParametroMensual:
    periodo = reglas.periodo_de(fecha)
    try:
        return ParametroMensual.objects.get(periodo=periodo)
    except ParametroMensual.DoesNotExist:
        raise ValidationError(
            f"El Oficial de Cumplimiento aún no registra el tipo de cambio promedio SBS para "
            f"{periodo:%m/%Y}. No es posible calcular el umbral normativo (Art. 32.3).") from None


def _rango_dia(fecha_hora):
    local = timezone.localtime(fecha_hora)
    inicio = timezone.make_aware(datetime.combine(local.date(), time.min))
    return inicio, inicio + timedelta(days=1)


def buscar_en_listas(nombre: str, documento: str = ""):
    """Coincidencia por número de documento exacto o por nombre normalizado (todas las palabras)."""
    documento = (documento or "").strip().upper()
    qs = ListaVigilancia.objects.filter(activo=True)
    filtro = Q()
    if documento:
        filtro |= Q(numero_documento__iexact=documento)
    palabras = [p for p in normalizar(nombre).split() if len(p) > 2]
    if len(palabras) >= 2:
        q_nombre = Q()
        for p in palabras:
            q_nombre &= Q(nombre__icontains=p)
        filtro |= q_nombre
    if not filtro:
        return ListaVigilancia.objects.none()
    candidatos = qs.filter(filtro)
    # Confirmación sin tildes para nombres
    resultado = []
    for c in candidatos:
        if documento and c.numero_documento.upper() == documento:
            resultado.append(c)
        elif all(p in normalizar(c.nombre) for p in palabras):
            resultado.append(c)
    return resultado


# --- Registro --------------------------------------------------------------

@transaction.atomic
def registrar_operacion(op: Operacion, usuario) -> Operacion:
    """
    Completa, evalúa y guarda una operación capturada en caja.
    `op` llega con los datos del formulario (sin guardar).
    """
    cliente: Cliente = Cliente.objects.select_for_update().get(pk=op.cliente_id)
    fecha_local = timezone.localtime(op.fecha_hora).date()

    if cliente.bloqueado:
        raise ValidationError("Por políticas internas no es posible realizar esta operación. "
                              "Comunique al Oficial de Cumplimiento.")
    if not reglas.es_mayor_de_edad(cliente.fecha_nacimiento, fecha_local):
        raise ValidationError("El cliente es menor de edad: está prohibido su ingreso y juego (Art. 3).")

    parametro = parametro_vigente(fecha_local)

    # Fotografía de los datos del cliente
    op.cajero = usuario
    op.cliente_nombre = cliente.nombre_completo
    op.cliente_tipo_documento = cliente.tipo_documento
    op.cliente_numero_documento = cliente.numero_documento
    op.cliente_edad = cliente.edad(fecha_local)
    op.cliente_nacionalidad = cliente.nacionalidad
    op.cliente_domicilio = ", ".join(x for x in [cliente.domicilio, cliente.distrito, cliente.provincia,
                                                 cliente.departamento] if x)
    op.condicion_pep = cliente.condicion_pep
    op.regimen = cliente.regimen
    op.dj_vigente_al_registrar = cliente.dj_vigente

    # Montos
    op.tipo_cambio = parametro.tipo_cambio_promedio
    op.monto_pen = reglas.monto_en_soles(op.monto, op.moneda, op.tipo_cambio)
    inicio, fin = _rango_dia(op.fecha_hora)
    previo = (Operacion.objects.filter(cliente=cliente, fecha_hora__gte=inicio, fecha_hora__lt=fin,
                                       estado__in=ESTADOS_VIGENTES, tipo=TipoOperacion.CANJE)
              .aggregate(t=Sum("monto_pen"))["t"] or Decimal("0"))
    op.acumulado_dia_pen = previo + (op.monto_pen if op.tipo == TipoOperacion.CANJE else 0)

    ev = reglas.evaluar_operacion(
        tipo=op.tipo, monto_pen=op.monto_pen, acumulado_dia_pen=op.acumulado_dia_pen,
        tipo_cambio=op.tipo_cambio, es_pep=cliente.es_pep_o_vinculado,
        no_residente=not cliente.es_residente, regimen_reforzado=cliente.es_reforzado,
        premio_en_especie=op.premio_en_especie, umbral_interno_pen=parametro.umbral_interno_pen,
        umbral_usd=parametro.umbral_usd, umbral_supervisor_pen=parametro.umbral_supervisor_pen,
    )
    op.supera_umbral_interno = ev.supera_umbral_interno
    op.supera_umbral_normativo = ev.supera_umbral_normativo
    op.requiere_acta = ev.requiere_acta
    motivos = list(ev.motivos_supervisor)

    if not op.a_favor_propio:
        motivos.append("Pago a favor de tercero: requiere poder notarial y aprobación de Gerencia General (Art. 21.3)")

    # Verificación en listas (Art. 22.6 y Título VI)
    coincidencias = list(buscar_en_listas(cliente.nombre_completo, cliente.numero_documento))
    if not op.a_favor_propio and op.beneficiario_nombre:
        coincidencias += list(buscar_en_listas(op.beneficiario_nombre, op.beneficiario_documento))
    csnu = [c for c in coincidencias if c.es_csnu]
    otras = [c for c in coincidencias if not c.es_csnu]

    if csnu:
        op.estado = EstadoOperacion.BLOQUEADA
        motivos.insert(0, "Coincidencia con listas del CSNU: no entregar fichas, dinero ni premio (Art. 30.1)")
    elif motivos or otras:
        op.estado = EstadoOperacion.PENDIENTE
        if otras:
            motivos.append("Coincidencia con listas que contribuyen (Art. 30.2)")
    else:
        op.estado = EstadoOperacion.REGISTRADA

    op.requiere_supervisor = op.estado != EstadoOperacion.REGISTRADA
    op.motivos_supervisor = "\n".join(motivos)
    op.save()

    _generar_alertas(op, cliente, csnu, otras)
    log.info("RO %s registrada por %s (estado=%s)", op.correlativo, usuario, op.estado)
    return op


def _alerta(op, cliente, tipo, descripcion, criticidad=Criticidad.MEDIA):
    return Alerta.objects.create(operacion=op, cliente=cliente, tipo=tipo,
                                 descripcion=descripcion[:300], criticidad=criticidad)


def _alerta_unica(op, cliente, tipo, descripcion, criticidad=Criticidad.MEDIA, desde=None):
    """Evita duplicar alertas de perfil (DJ, patrón, ingresos) mientras haya una pendiente de revisión."""
    pendientes = Alerta.objects.filter(cliente=cliente, tipo=tipo, estado="NUEVA")
    if desde is not None:
        pendientes = pendientes.filter(creada_en__gte=desde)
    if not pendientes.exists():
        _alerta(op, cliente, tipo, descripcion, criticidad)


def _generar_alertas(op: Operacion, cliente: Cliente, csnu, otras):
    for c in csnu:
        _alerta(op, cliente, TipoAlerta.LISTA_CSNU,
                f"Posible coincidencia con {c.get_tipo_lista_display()}: {c.nombre} {c.numero_documento}",
                Criticidad.CRITICA)
    for c in otras:
        _alerta(op, cliente, TipoAlerta.LISTA_OTRAS,
                f"Posible coincidencia con {c.get_tipo_lista_display()}: {c.nombre}", Criticidad.ALTA)

    if cliente.es_reforzado:  # Art. 19.4: toda operación genera alerta al OC
        _alerta(op, cliente, TipoAlerta.PEP_REFORZADO,
                "Cliente en régimen reforzado: " + "; ".join(cliente.motivos_reforzado()), Criticidad.ALTA)
    if op.monto_pen >= reglas.UMBRAL_SUPERVISOR_PEN:
        _alerta(op, cliente, TipoAlerta.MONTO_ALTO, f"Operación por S/ {op.monto_pen:,.2f}", Criticidad.ALTA)
    if op.tipo == TipoOperacion.CANJE and op.monto_pen < reglas.UMBRAL_INTERNO_PEN <= op.acumulado_dia_pen:
        _alerta(op, cliente, TipoAlerta.ACUMULADO,
                f"Acumulado del día S/ {op.acumulado_dia_pen:,.2f} supera el umbral interno con operaciones menores")
    if not op.a_favor_propio:
        _alerta(op, cliente, TipoAlerta.PAGO_TERCERO,
                f"Pago solicitado a favor de {op.beneficiario_nombre or 'tercero'}", Criticidad.ALTA)
    if not op.dj_vigente_al_registrar:
        _alerta_unica(op, cliente, TipoAlerta.DJ_NO_VIGENTE,
                "El cliente no tenía declaración jurada vigente: debe llenarla y firmarla (Art. 22.5)",
                Criticidad.BAJA)

    base = Operacion.objects.filter(cliente=cliente, estado__in=ESTADOS_VIGENTES)
    # Fraccionamiento: 2+ canjes entre S/ 2,500 y 2,999 en 24 h
    if (op.tipo == TipoOperacion.CANJE
            and reglas.FRACCIONAMIENTO_MIN_PEN <= op.monto_pen <= reglas.FRACCIONAMIENTO_MAX_PEN):
        montos = list(base.filter(tipo=TipoOperacion.CANJE, fecha_hora__gte=op.fecha_hora - timedelta(hours=24),
                                  fecha_hora__lte=op.fecha_hora).values_list("monto_pen", flat=True))
        if reglas.es_posible_fraccionamiento(montos):
            _alerta(op, cliente, TipoAlerta.FRACCIONAMIENTO,
                    "Dos o más canjes entre S/ 2,500 y S/ 2,999 en 24 horas", Criticidad.ALTA)
    # Ganador reiterado: 3+ premios en 90 días
    if op.tipo == TipoOperacion.PREMIO:
        n = base.filter(tipo=TipoOperacion.PREMIO, fecha_hora__gte=op.fecha_hora - timedelta(days=90)).count()
        if reglas.es_ganador_reiterado(n):
            _alerta(op, cliente, TipoAlerta.GANADOR_REITERADO, f"{n} premios en los últimos 90 días")
    # Patrón mensual e ingresos
    local = timezone.localtime(op.fecha_hora)
    inicio_mes = timezone.make_aware(datetime(local.year, local.month, 1))
    canjes = base.filter(tipo=TipoOperacion.CANJE)
    mes_actual = canjes.filter(fecha_hora__gte=inicio_mes).aggregate(t=Sum("monto_pen"))["t"] or Decimal("0")
    inicio_6m = timezone.make_aware(datetime.combine(reglas.sumar_meses(inicio_mes.date(), -6), time.min))
    total_6m = canjes.filter(fecha_hora__gte=inicio_6m, fecha_hora__lt=inicio_mes).aggregate(
        t=Sum("monto_pen"))["t"] or Decimal("0")
    if reglas.es_cambio_abrupto(mes_actual, total_6m / 6):
        _alerta_unica(op, cliente, TipoAlerta.CAMBIO_PATRON,
                f"Canjes del mes S/ {mes_actual:,.2f} superan 3 veces su promedio de 6 meses (S/ {total_6m / 6:,.2f})")
    if reglas.es_incompatible_con_ingresos(mes_actual, cliente.ingreso_tope):
        _alerta_unica(op, cliente, TipoAlerta.INGRESOS,
                f"Canjes del mes S/ {mes_actual:,.2f} superan 3 veces el ingreso declarado "
                f"({cliente.get_rango_ingreso_display()})")

    # Notificación por correo según ConfiguracionSistema
    try:
        from core.models import ConfiguracionSistema, enviar_notificacion_email
        cfg = ConfiguracionSistema.get_solo()
        if cfg.smtp_activo:
            if csnu and cfg.notificar_coincidencia_listas:
                enviar_notificacion_email(
                    asunto=f"ALERTA CRÍTICA CSNU · {op.sala}",
                    cuerpo=f"Se detectó una coincidencia con listas vinculantes CSNU.\n\n"
                           f"Operación: {op.correlativo}\n"
                           f"Cliente: {cliente.nombre_completo} ({cliente.tipo_documento} {cliente.numero_documento})\n"
                           f"Sala: {op.sala}\n"
                           f"Estado: DETENIDA / BLOQUEADA (Art. 30.1)\n"
                           f"Fecha: {timezone.localtime(op.fecha_hora):%d/%m/%Y %H:%M}\n",
                    sala=op.sala,
                )
            elif op.requiere_supervisor and cfg.notificar_operacion_retenida:
                enviar_notificacion_email(
                    asunto=f"Operación Retenida · {op.sala} ({op.correlativo})",
                    cuerpo=f"Se retuvo una operación que requiere visto bueno de supervisor.\n\n"
                           f"Correlativo: {op.correlativo}\n"
                           f"Monto: {op.moneda} {op.monto:,.2f}\n"
                           f"Sala: {op.sala}\n"
                           f"Cajero: {op.cajero.get_full_name() or op.cajero.username}\n"
                           f"Motivos:\n{op.motivos_supervisor}\n",
                    sala=op.sala,
                )
    except Exception as exc:
        log.warning("No se pudo emitir notificación por email: %s", exc)


# --- Aprobación, rechazo y liberación --------------------------------------

@transaction.atomic
def aprobar_operacion(op: Operacion, usuario, observacion: str = "") -> Operacion:
    """Art. 22.7: el supervisor verifica la aprobación vigente del Art. 19.3 antes de liberar."""
    if op.estado != EstadoOperacion.PENDIENTE:
        raise ValidationError("Sólo se aprueban operaciones retenidas.")
    if not usuario.tiene_rol(Rol.SUPERVISOR, Rol.GERENCIA, Rol.OFICIAL):
        raise ValidationError("No tiene permisos para aprobar operaciones retenidas.")
    if op.cajero_id == usuario.pk and not usuario.is_superuser:
        raise ValidationError("Quien registra la operación no puede aprobarla.")
    cliente = op.cliente
    if cliente.es_reforzado and not cliente.reforzado_aprobado:
        raise ValidationError("El cliente está en régimen reforzado y no tiene la aprobación de Gerencia General "
                              "(Art. 19.3). Solicítela antes de liberar la operación.")
    if not op.a_favor_propio:
        if not usuario.tiene_rol(Rol.GERENCIA):
            raise ValidationError("El pago a terceros sólo lo aprueba la Gerencia General (Art. 21.3).")
        if not op.autorizacion_tercero:
            raise ValidationError("Adjunte el poder notarial antes de aprobar el pago a un tercero.")
    if op.alertas.filter(tipo=TipoAlerta.LISTA_OTRAS, estado="NUEVA").exists() and not usuario.es_oficial:
        raise ValidationError("La coincidencia con listas debe ser analizada por el Oficial de Cumplimiento (Art. 30.2).")
    op.estado = EstadoOperacion.REGISTRADA
    op.aprobado_por = usuario
    op.aprobado_en = timezone.now()
    op.observacion = (op.observacion + "\n" + observacion).strip()
    op.save(update_fields=["estado", "aprobado_por", "aprobado_en", "observacion"])
    return op


@transaction.atomic
def rechazar_operacion(op: Operacion, usuario, motivo: str) -> Operacion:
    """Art. 23: no se realiza la operación; el rechazo se registra y se informa al OC el mismo día."""
    if op.estado == EstadoOperacion.RECHAZADA:
        raise ValidationError("La operación ya fue rechazada.")
    if not motivo.strip():
        raise ValidationError("Indique el motivo del rechazo (no se comunica al cliente).")
    op.estado = EstadoOperacion.RECHAZADA
    op.observacion = (op.observacion + f"\nRechazada por {usuario}: {motivo}").strip()
    op.save(update_fields=["estado", "observacion"])
    return op


@transaction.atomic
def resolver_coincidencia_csnu(op: Operacion, usuario, es_homonimo: bool, sustento: str) -> Operacion:
    """Art. 30.1 y 30.3: sólo el OC confirma coincidencia real o descarta homónimo."""
    if not usuario.es_oficial:
        raise ValidationError("Sólo el Oficial de Cumplimiento resuelve coincidencias con listas.")
    if op.estado != EstadoOperacion.BLOQUEADA:
        raise ValidationError("La operación no está detenida por listas.")
    if not sustento.strip():
        raise ValidationError("Documente el análisis.")
    ahora = timezone.now()
    op.alertas.filter(tipo=TipoAlerta.LISTA_CSNU).update(
        estado="DESCARTADA" if es_homonimo else "ESCALADA", revisada_por=usuario, revisada_en=ahora,
        comentario=sustento)
    if es_homonimo:
        otros_motivos = [m for m in op.motivos_supervisor.splitlines() if m and "CSNU" not in m]
        op.estado = EstadoOperacion.PENDIENTE if otros_motivos else EstadoOperacion.REGISTRADA
        op.observacion = (op.observacion + f"\nHomónimo descartado por el OC: {sustento}").strip()
    else:
        op.cliente.bloqueado = True
        op.cliente.motivo_bloqueo = "Coincidencia confirmada con listas CSNU"
        op.cliente.save(update_fields=["bloqueado", "motivo_bloqueo"])
        op.observacion = (op.observacion + "\nCoincidencia CSNU confirmada: fondos inmovilizados, comunicar a "
                                           "UIF-Perú sin demora (Art. 30.1.4).").strip()
    op.save(update_fields=["estado", "observacion"])
    return op
