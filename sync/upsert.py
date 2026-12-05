"""Lógica de upsert para cada modelo que se sincroniza desde las salas."""
from django.utils import timezone


# ── Helpers ────────────────────────────────────────────────────────────────

def _get_or_none(model, **kwargs):
    try:
        return model.objects.get(**kwargs)
    except model.DoesNotExist:
        return None


def _usuario_sistema():
    """Retorna el superusuario del servidor para asignar como creado_por."""
    from django.contrib.auth import get_user_model
    User = get_user_model()
    return User.objects.filter(is_superuser=True).first()


# ── Clientes ───────────────────────────────────────────────────────────────

def upsert_cliente(data: dict) -> tuple[object, bool]:
    """Crea o actualiza un cliente por UUID. Merge por DNI si UUID no existe."""
    from clientes.models import Cliente

    uid = data.get("uuid")
    tipo_doc = data.get("tipo_documento", "")
    num_doc = data.get("numero_documento", "")

    obj = None
    if uid:
        obj = _get_or_none(Cliente, uuid=uid)
    if obj is None and tipo_doc and num_doc:
        obj = _get_or_none(Cliente, tipo_documento=tipo_doc, numero_documento=num_doc)

    campos = [
        "tipo_documento", "numero_documento", "apellido_paterno", "apellido_materno",
        "nombres", "fecha_nacimiento", "nacionalidad", "es_residente", "pais_residencia",
        "estado_civil", "conyuge_nombre", "domicilio", "distrito", "provincia",
        "departamento", "telefono", "correo", "ocupacion", "actividad_economica",
        "empleador", "ruc_empleador", "cargo", "antiguedad", "rango_ingreso",
        "proposito_relacion", "condicion_pep", "pep_cargo", "pep_institucion",
        "pep_periodo", "pep_vinculado_nombre", "pep_parentesco", "investigado",
        "vinculado_investigado", "pais_alto_riesgo", "riesgo_residual",
        "reforzado_manual", "autoriza_datos", "bloqueado", "motivo_bloqueo",
    ]

    creado = obj is None
    if creado:
        kwargs = {c: data[c] for c in campos if c in data}
        kwargs["uuid"] = uid
        kwargs["creado_por"] = _usuario_sistema()
        obj = Cliente(**kwargs)
    else:
        for c in campos:
            if c in data:
                setattr(obj, c, data[c])
        if uid and str(obj.uuid) != str(uid):
            obj.uuid = uid

    obj.sincronizado_en = timezone.now()
    obj.save()
    return obj, creado


# ── Operaciones ────────────────────────────────────────────────────────────

def upsert_operacion(data: dict, sala) -> tuple[object, bool]:
    from operaciones.models import Operacion
    from clientes.models import Cliente

    uid = data.get("uuid")
    obj = _get_or_none(Operacion, uuid=uid) if uid else None
    creado = obj is None

    cliente_uuid = data.get("cliente_uuid")
    cliente = _get_or_none(Cliente, uuid=cliente_uuid) if cliente_uuid else None

    campos_foto = [
        "cliente_nombre", "cliente_tipo_documento", "cliente_numero_documento",
        "cliente_edad", "cliente_nacionalidad", "cliente_domicilio",
        "condicion_pep", "regimen",
    ]
    campos_op = [
        "tipo", "modalidad", "fecha_hora", "lugar", "monto", "moneda",
        "tipo_cambio", "monto_pen", "medio_pago", "entidad_financiera",
        "numero_cuenta", "origen_fondos", "origen_fondos_detalle",
        "tipo_promocion", "nombre_promocion", "descripcion_premio",
        "premio_en_especie", "a_favor_propio", "beneficiario_tipo",
        "beneficiario_nombre", "beneficiario_documento", "beneficiario_es_pep",
        "beneficiario_final", "acumulado_dia_pen", "supera_umbral_interno",
        "supera_umbral_normativo", "requiere_supervisor", "motivos_supervisor",
        "requiere_acta", "dj_vigente_al_registrar", "estado", "observacion",
        "contingencia", "conservar_hasta", "correlativo",
    ]

    if creado:
        kwargs = {c: data[c] for c in campos_op + campos_foto if c in data}
        kwargs["uuid"] = uid
        kwargs["sala"] = sala
        kwargs["cajero"] = _usuario_sistema()
        if cliente:
            kwargs["cliente"] = cliente
        obj = Operacion(**kwargs)
    else:
        for c in campos_op + campos_foto:
            if c in data:
                setattr(obj, c, data[c])

    obj.sincronizado_en = timezone.now()
    obj.save()
    return obj, creado


# ── Alertas ────────────────────────────────────────────────────────────────

def upsert_alerta(data: dict) -> tuple[object, bool]:
    from operaciones.models import Alerta
    from clientes.models import Cliente

    uid = data.get("uuid")
    obj = _get_or_none(Alerta, uuid=uid) if uid else None
    creado = obj is None

    cliente = _get_or_none(Cliente, uuid=data.get("cliente_uuid"))

    campos = ["tipo", "criticidad", "descripcion", "estado", "creada_en"]

    if creado:
        kwargs = {c: data[c] for c in campos if c in data}
        kwargs["uuid"] = uid
        if cliente:
            kwargs["cliente"] = cliente
        obj = Alerta(**kwargs)
    else:
        for c in campos:
            if c in data:
                setattr(obj, c, data[c])

    obj.sincronizado_en = timezone.now()
    obj.save()
    return obj, creado


# ── Operaciones inusuales ──────────────────────────────────────────────────

def upsert_inusual(data: dict, sala) -> tuple[object, bool]:
    from operaciones.models import OperacionInusual
    from clientes.models import Cliente

    uid = data.get("uuid")
    obj = _get_or_none(OperacionInusual, uuid=uid) if uid else None
    creado = obj is None

    cliente = _get_or_none(Cliente, uuid=data.get("cliente_uuid"))

    campos = [
        "fecha_hora_deteccion", "detectado_por", "cargo_detector",
        "cliente_no_identificado", "tipo_operacion", "monto", "moneda",
        "medio_pago", "forma_pago", "origen_fondos", "numero_comprobante",
        "condicion_participante", "descripcion_hechos", "senales_alerta",
        "fuente_senal", "realizada", "evidencia_descripcion",
        "conclusion", "conservar_hasta", "codigo",
    ]

    if creado:
        kwargs = {c: data[c] for c in campos if c in data}
        kwargs["uuid"] = uid
        kwargs["sala"] = sala
        kwargs["reportado_por"] = _usuario_sistema()
        if cliente:
            kwargs["cliente"] = cliente
        obj = OperacionInusual(**kwargs)
    else:
        for c in campos:
            if c in data:
                setattr(obj, c, data[c])

    obj.sincronizado_en = timezone.now()
    obj.save()
    return obj, creado
