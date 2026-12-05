import csv
import io
import json
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from clientes.models import Cliente
from clientes.views import datos_anexo_iii
from core import formatos
from core.archivos import validar_archivo
from core.models import Rol
from core.permisos import CAJA, CONSULTA_CUMPLIMIENTO, SUPERVISION, rol_requerido, servir_archivo
from core.views import respuesta_docx

from . import services
from .exportar import libro_ro, verificar_integridad
from .forms import CalificacionForm, FiltroOperacionesForm, InusualForm, OperacionForm
from .models import (Alerta, ConclusionInusual, EnvioRO, EstadoAlerta, EstadoOperacion, Operacion,
                     OperacionInusual, TipoOperacion)

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _filtrar(request, qs):
    form = FiltroOperacionesForm(request.GET or None)
    if form.is_valid():
        d = form.cleaned_data
        if d["desde"]:
            qs = qs.filter(fecha_hora__date__gte=d["desde"])
        if d["hasta"]:
            qs = qs.filter(fecha_hora__date__lte=d["hasta"])
        if d.get("empresa"):
            qs = qs.filter(sala__empresa=d["empresa"])
        if d["sala"]:
            qs = qs.filter(sala=d["sala"])
        if d["tipo"]:
            qs = qs.filter(tipo=d["tipo"])
        if d["estado"]:
            qs = qs.filter(estado=d["estado"])
        if d["solo_normativo"]:
            qs = qs.filter(supera_umbral_normativo=True)
        if d["q"]:
            qs = qs.filter(Q(cliente_nombre__icontains=d["q"]) | Q(cliente_numero_documento__icontains=d["q"]) |
                           Q(correlativo__icontains=d["q"]))
    return form, qs


@rol_requerido(*CAJA, Rol.AUDITOR)
def lista(request):
    qs = Operacion.objects.select_related("sala", "sala__empresa", "cajero")
    if request.user.rol in (Rol.CAJERO, Rol.SUPERVISOR) and request.user.sala_id and not request.user.is_superuser:
        qs = qs.filter(sala=request.user.sala)
    form, qs = _filtrar(request, qs)
    if request.user.rol in (Rol.CAJERO, Rol.SUPERVISOR) and request.user.sala_id and not request.user.is_superuser:
        form.fields["sala"].queryset = form.fields["sala"].queryset.filter(pk=request.user.sala_id)
        if "empresa" in form.fields and request.user.sala.empresa_id:
            form.fields["empresa"].queryset = form.fields["empresa"].queryset.filter(pk=request.user.sala.empresa_id)
    totales = qs.exclude(estado=EstadoOperacion.RECHAZADA).aggregate(n=Count("id"), total=Sum("monto_pen"))
    pagina = Paginator(qs, 30).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "operaciones/lista.html", {
        "form": form, "pagina": pagina, "totales": totales, "params": params.urlencode()})


@rol_requerido(*CAJA)
def nueva(request):
    cliente = None
    if request.GET.get("cliente"):
        cliente = get_object_or_404(Cliente, pk=request.GET["cliente"])
    elif request.GET.get("doc"):
        doc = request.GET["doc"].strip().upper()
        encontrados = Cliente.objects.filter(numero_documento=doc)
        if encontrados.count() == 1:
            return redirect(f"{request.path}?cliente={encontrados.first().pk}")
        if not encontrados:
            messages.info(request, "Cliente no registrado. Complete su ficha de conocimiento (Art. 18).")
            return redirect(f"/clientes/nuevo/?doc={doc}&next={request.path}")
        return render(request, "operaciones/buscar_cliente.html", {"encontrados": encontrados, "doc": doc})
    if cliente is None:
        return render(request, "operaciones/buscar_cliente.html", {})

    form = OperacionForm(request.POST or None, request.FILES or None, usuario=request.user)
    if request.method == "POST" and form.is_valid():
        op = form.save(commit=False)
        op.cliente = cliente
        try:
            op = services.registrar_operacion(op, request.user)
        except ValidationError as e:
            for m in e.messages:
                messages.error(request, m)
        else:
            if op.estado == EstadoOperacion.BLOQUEADA:
                messages.error(request, "OPERACIÓN DETENIDA. No entregue fichas, dinero ni premio y no comente el "
                                        "motivo al cliente. El supervisor debe comunicar al OC de inmediato.")
            elif op.estado == EstadoOperacion.PENDIENTE:
                messages.warning(request, "Operación RETENIDA: llame al supervisor de sala (Art. 22.7).")
            else:
                if op.es_premio:
                    messages.success(request, f"Operación de Premio {op.correlativo} registrada. Ya puede descargar el Acta de Entrega prellenada en Word para que el ganador la firme.")
                else:
                    messages.success(request, f"Operación {op.correlativo} registrada.")
            if not op.dj_vigente_al_registrar:
                messages.warning(request, "El cliente no tiene declaración jurada vigente: descargue el formato, "
                                          "hágalo firmar y súbalo (Art. 22.5).")
            return redirect("operacion_detalle", pk=op.pk)
    return render(request, "operaciones/form.html", {"form": form, "cliente": cliente})


@rol_requerido(*CAJA, Rol.AUDITOR)
def detalle(request, pk):
    op = get_object_or_404(Operacion.objects.select_related("sala", "sala__empresa", "cajero", "cliente", "aprobado_por"), pk=pk)
    if request.user.rol in (Rol.CAJERO, Rol.SUPERVISOR) and request.user.sala_id and op.sala_id != request.user.sala_id and not request.user.is_superuser:
        messages.error(request, "No tiene permisos para consultar operaciones de otra sala.")
        return redirect("operaciones")

    supervisores_disponibles = []
    if op.estado == EstadoOperacion.PENDIENTE:
        from core.models import Usuario
        qs_sup = Usuario.objects.filter(is_active=True).exclude(pk=op.cajero_id)
        if op.sala_id:
            qs_sup = qs_sup.filter(
                Q(sala_id=op.sala_id, rol__in=[Rol.SUPERVISOR, Rol.ADMINISTRADOR, Rol.OFICIAL]) |
                Q(rol__in=[Rol.OFICIAL, Rol.GERENCIA]) |
                Q(is_superuser=True)
            )
        else:
            qs_sup = qs_sup.filter(
                Q(rol__in=[Rol.SUPERVISOR, Rol.ADMINISTRADOR, Rol.OFICIAL, Rol.GERENCIA]) | Q(is_superuser=True)
            )
        supervisores_disponibles = list(qs_sup.order_by("first_name", "username"))

    return render(request, "operaciones/detalle.html", {
        "op": op,
        "alertas": op.alertas.all() if request.user.es_oficial else None,
        "puede_aprobar": request.user.tiene_rol(*SUPERVISION) and op.estado == EstadoOperacion.PENDIENTE,
        "puede_resolver_csnu": request.user.es_oficial and op.estado == EstadoOperacion.BLOQUEADA,
        "supervisores_disponibles": supervisores_disponibles,
    })


@require_POST
@rol_requerido(*SUPERVISION)
def aprobar(request, pk):
    op = get_object_or_404(Operacion, pk=pk)
    try:
        if "poder" in request.FILES:
            validar_archivo(request.FILES["poder"])
            op.autorizacion_tercero = request.FILES["poder"]
            op.save(update_fields=["autorizacion_tercero"])
        services.aprobar_operacion(op, request.user, request.POST.get("texto", ""))
        messages.success(request, "Operación liberada. Puede entregar fichas, dinero o premio.")
    except ValidationError as e:
        for m in e.messages:
            messages.error(request, m)
    return redirect("operacion_detalle", pk=pk)


@require_POST
@rol_requerido(*CAJA)
def aprobar_con_token(request, pk):
    """
    Permite autorizar una operación retenida en caja usando el PIN o Token del Supervisor,
    sin que el cajero tenga que cerrar sesión ni cambiar de usuario.
    """
    op = get_object_or_404(Operacion.objects.select_related("sala"), pk=pk)
    if op.estado != EstadoOperacion.PENDIENTE:
        messages.error(request, "La operación no se encuentra retenida.")
        return redirect("operacion_detalle", pk=pk)

    from core.models import Usuario
    supervisor_id = request.POST.get("supervisor_id")
    pin_token = request.POST.get("pin_token", "").strip()
    texto = request.POST.get("texto", "").strip()

    if not supervisor_id or not pin_token:
        messages.error(request, "Debe seleccionar al supervisor e ingresar el PIN o Token de autorización.")
        return redirect("operacion_detalle", pk=pk)

    try:
        supervisor = Usuario.objects.get(pk=supervisor_id, is_active=True)
    except Usuario.DoesNotExist:
        messages.error(request, "Supervisor no encontrado o inactivo.")
        return redirect("operacion_detalle", pk=pk)

    if not supervisor.tiene_rol(*SUPERVISION):
        messages.error(request, "El usuario seleccionado no cuenta con rol de supervisión.")
        return redirect("operacion_detalle", pk=pk)

    if op.cajero_id == supervisor.pk and not supervisor.is_superuser:
        messages.error(request, "El supervisor no puede ser la misma persona que registró la operación (Art. 22.7).")
        return redirect("operacion_detalle", pk=pk)

    if supervisor.rol == Rol.SUPERVISOR and supervisor.sala_id and supervisor.sala_id != op.sala_id and not supervisor.is_superuser:
        messages.error(request, "El supervisor asignado pertenece a una sala diferente a la de la operación.")
        return redirect("operacion_detalle", pk=pk)

    if not supervisor.check_pin(pin_token):
        messages.error(request, "PIN / Token de autorización incorrecto para el supervisor seleccionado.")
        return redirect("operacion_detalle", pk=pk)

    try:
        if "poder" in request.FILES:
            validar_archivo(request.FILES["poder"])
            op.autorizacion_tercero = request.FILES["poder"]
            op.save(update_fields=["autorizacion_tercero"])

        obs = f"Aprobado en caja mediante PIN/Token de {supervisor.get_full_name() or supervisor.username}"
        if texto:
            obs += f" · {texto}"
        services.aprobar_operacion(op, supervisor, obs)
        messages.success(request, f"¡Operación liberada con éxito por {supervisor.get_full_name() or supervisor.username}! Proceda con la entrega.")
    except ValidationError as e:
        for m in e.messages:
            messages.error(request, m)

    return redirect("operacion_detalle", pk=pk)


@require_POST
@rol_requerido(*CAJA)
def rechazar(request, pk):
    op = get_object_or_404(Operacion, pk=pk)
    try:
        services.rechazar_operacion(op, request.user, request.POST.get("texto", ""))
        messages.warning(request, "Operación rechazada. Comunique al cliente: “Por políticas internas no podemos "
                                  "realizar esta operación en este momento”. El OC fue informado.")
    except ValidationError as e:
        for m in e.messages:
            messages.error(request, m)
    return redirect("operacion_detalle", pk=pk)


@require_POST
@rol_requerido(Rol.OFICIAL)
def resolver_csnu(request, pk):
    op = get_object_or_404(Operacion, pk=pk)
    try:
        services.resolver_coincidencia_csnu(op, request.user, request.POST.get("decision") == "homonimo",
                                            request.POST.get("texto", ""))
        messages.success(request, "Análisis de coincidencia registrado.")
    except ValidationError as e:
        for m in e.messages:
            messages.error(request, m)
    return redirect("operacion_detalle", pk=pk)


@rol_requerido(*CAJA, Rol.AUDITOR)
def descargar_acta(request, pk, campo):
    op = get_object_or_404(Operacion, pk=pk)
    archivo = {"acta": op.acta_entrega, "poder": op.autorizacion_tercero}.get(campo)
    return servir_archivo(archivo, f"{campo}_{op.correlativo}")


@rol_requerido(*CAJA)
def anexo_iii_operacion(request, pk):
    """Anexo III prellenado con los datos del cliente y de esta operación (sección D, E y F)."""
    op = get_object_or_404(Operacion.objects.select_related("cliente", "sala", "sala__empresa"), pk=pk)
    datos_op = {
        "origen": {"SALARIO": "Salario", "NEGOCIO": "Negocio", "GANANCIAS": "Ganancias de juego",
                   "AHORRO": "Ahorro", "OTRO": "Otro"}.get(op.origen_fondos),
        "origen_detalle": op.origen_fondos_detalle,
        "tipo": op.get_modalidad_display(), "fecha": f"{timezone.localtime(op.fecha_hora):%d/%m/%Y}",
        "monto": f"{op.monto:,.2f}", "moneda": op.moneda, "entidad": op.entidad_financiera,
        "cuenta": op.numero_cuenta, "a_favor_propio": "Sí" if op.a_favor_propio else "No",
        "beneficiario": op.beneficiario_nombre, "beneficiario_doc": op.beneficiario_documento,
    }
    datos = datos_anexo_iii(op.cliente, request.user)
    datos["ficha"] = op.correlativo
    empresa = op.sala.empresa.razon_social if op.sala and op.sala.empresa else settings.EMPRESA_NOMBRE
    return respuesta_docx(formatos.anexo_iii(empresa, datos, datos_op),
                          f"Anexo_III_{op.correlativo}.docx")


@rol_requerido(*CAJA, Rol.AUDITOR)
def operacion_acta_premio(request, pk):
    """Acta formal de entrega y recepción de premio prellenada (Art. 33.2 · Ex-REGAP)."""
    op = get_object_or_404(Operacion.objects.select_related("cliente", "sala", "sala__empresa", "cajero"), pk=pk)
    empresa = op.sala.empresa if op.sala and op.sala.empresa else None
    empresa_nombre = empresa.razon_social if empresa else settings.EMPRESA_NOMBRE
    cli = op.cliente

    d = {
        "ruc": empresa.ruc if empresa else "—",
        "codigo_uif": empresa.codigo_uif if empresa else "—",
        "sala": str(op.sala),
        "sala_direccion": f"{op.sala.direccion}, {op.sala.distrito}, {op.sala.provincia}" if op.sala else "—",
        "correlativo": op.correlativo,
        "fecha_hora": f"{timezone.localtime(op.fecha_hora):%d/%m/%Y %H:%M}",
        "cliente_nombre": op.cliente_nombre or (cli.nombre_completo if cli else "—"),
        "cliente_tipo_doc": op.cliente_tipo_documento or (cli.tipo_documento if cli else "DNI"),
        "cliente_num_doc": op.cliente_numero_documento or (cli.numero_documento if cli else "—"),
        "cliente_nacionalidad": op.cliente_nacionalidad or (cli.nacionalidad if cli else "Peruana"),
        "cliente_residencia": "Residente" if (cli and cli.es_residente) else "No residente",
        "cliente_estado_civil": cli.get_estado_civil_display() if cli else "—",
        "cliente_domicilio": op.cliente_domicilio or (cli.domicilio if cli else "—"),
        "cliente_telefono": cli.telefono if cli else "—",
        "cliente_ocupacion": cli.ocupacion if cli else "—",
        "cliente_pep": op.get_condicion_pep_display() if hasattr(op, "get_condicion_pep_display") else "No es PEP",
        "tipo_promocion": op.get_tipo_promocion_display() if op.tipo_promocion else "Sorteo / Promoción Comercial",
        "nombre_promocion": op.nombre_promocion or "Sorteo de Sala",
        "descripcion_premio": op.descripcion_premio or "Premio dinerario",
        "en_especie": "Sí (Premio en especie)" if op.premio_en_especie else "No (Premio dinerario)",
        "monto_formateado": f"{op.moneda} {op.monto:,.2f} (Equiv. S/ {op.monto_pen:,.2f})",
        "medio_pago": f"{op.get_medio_pago_display()}{' - Cuenta ' + op.numero_cuenta if op.numero_cuenta else ''}",
        "a_favor_propio": "Sí" if op.a_favor_propio else "No",
        "beneficiario_tercero": op.beneficiario_nombre if not op.a_favor_propio else None,
        "tercero_doc": op.beneficiario_documento if not op.a_favor_propio else None,
    }

    contenido = formatos.acta_entrega_premio(empresa_nombre, d)
    return respuesta_docx(contenido, f"Acta_Premio_{op.correlativo}.docx")


@require_POST
@rol_requerido(*CAJA)
def operacion_subir_acta(request, pk):
    """Sube el acta de entrega de premio firmada y escaneada (Art. 33.2)."""
    op = get_object_or_404(Operacion, pk=pk)
    archivo = request.FILES.get("acta_entrega")
    is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest" or request.POST.get("ajax") == "1"
    next_url = request.POST.get("next")

    if not archivo:
        if is_ajax:
            return JsonResponse({"status": "error", "mensaje": "Debe seleccionar un archivo (PDF, JPG o PNG) del acta firmada."}, status=400)
        messages.error(request, "Debe seleccionar un archivo (PDF, JPG o PNG) del acta firmada.")
        return redirect(next_url or f"/operaciones/{pk}/")
    try:
        validar_archivo(archivo)
        op.acta_entrega = archivo
        op.save(update_fields=["acta_entrega"])
        msg = f"Acta de entrega firmada vinculada con éxito al registro {op.correlativo} (Art. 33.2)."
        if is_ajax:
            return JsonResponse({"status": "ok", "mensaje": msg, "correlativo": op.correlativo, "archivo_url": op.acta_entrega.url if op.acta_entrega else ""})
        messages.success(request, msg)
    except ValidationError as e:
        err_msg = ", ".join(e.messages) if hasattr(e, "messages") else str(e)
        if is_ajax:
            return JsonResponse({"status": "error", "mensaje": err_msg}, status=400)
        for m in (e.messages if hasattr(e, "messages") else [str(e)]):
            messages.error(request, m)

    if next_url:
        return redirect(next_url)
    return redirect("operacion_detalle", pk=pk)


# --- Exportación y remisión del RO (Art. 34) -------------------------------

@rol_requerido(*CONSULTA_CUMPLIMIENTO)
def exportar(request):
    qs = Operacion.objects.select_related("sala", "sala__empresa", "cajero").filter(
        estado=EstadoOperacion.REGISTRADA).order_by("fecha_hora")
    form, qs = _filtrar(request, qs)
    empresa_nombre = settings.EMPRESA_NOMBRE
    if form.is_valid() and form.cleaned_data.get("empresa"):
        empresa_nombre = form.cleaned_data["empresa"].razon_social
    elif request.user.sala and request.user.sala.empresa:
        empresa_nombre = request.user.sala.empresa.razon_social
    titulo = "Periodo: " + " – ".join(x for x in [request.GET.get("desde", ""), request.GET.get("hasta", "")] if x)
    contenido = libro_ro(qs, titulo, empresa_nombre)
    r = HttpResponse(contenido, content_type=XLSX)
    r["Content-Disposition"] = f'attachment; filename="RO_{timezone.localdate():%Y%m%d}.xlsx"'
    return r


@rol_requerido(*CONSULTA_CUMPLIMIENTO)
def envios(request):
    if request.method == "POST" and request.user.es_oficial:
        accion = request.POST.get("accion")
        if accion == "generar":
            desde, hasta = parse_date(request.POST.get("desde", "")), parse_date(request.POST.get("hasta", ""))
            if not desde or not hasta or desde > hasta:
                messages.error(request, "Indique un periodo válido.")
                return redirect("envios")
            qs = Operacion.objects.filter(estado=EstadoOperacion.REGISTRADA, supera_umbral_normativo=True,
                                          fecha_hora__date__gte=desde, fecha_hora__date__lte=hasta)
            obs = verificar_integridad(qs.select_related("sala"))
            envio = EnvioRO.objects.create(desde=desde, hasta=hasta, destinatario=request.POST.get("destinatario"),
                                           numero_registros=qs.count(), generado_por=request.user)
            if envio.destinatario == "UIF":
                qs.update(envio=envio)
            if obs:
                messages.warning(request, f"Envío preparado con {len(obs)} observaciones de integridad. "
                                          "Revise la hoja «Verificación» antes de remitir.")
            else:
                messages.success(request, f"Envío preparado: {envio.numero_registros} operaciones.")
        elif accion == "constancia":
            envio = get_object_or_404(EnvioRO, pk=request.POST.get("envio"))
            archivo = request.FILES.get("constancia")
            try:
                validar_archivo(archivo) if archivo else None
                if not archivo:
                    raise ValidationError("Adjunte la constancia de envío.")
                envio.constancia = archivo
                envio.enviado_en = timezone.now()
                envio.save(update_fields=["constancia", "enviado_en"])
                messages.success(request, "Constancia registrada (Art. 34.2).")
            except ValidationError as e:
                for m in e.messages:
                    messages.error(request, m)
        return redirect("envios")
    hoy = timezone.localdate()
    inicio_mes_anterior = (hoy.replace(day=1) - timedelta(days=1)).replace(day=1)
    return render(request, "operaciones/envios.html", {
        "envios": EnvioRO.objects.select_related("generado_por")[:30],
        "desde": inicio_mes_anterior, "hasta": hoy.replace(day=1) - timedelta(days=1)})


@rol_requerido(*CONSULTA_CUMPLIMIENTO)
def envio_excel(request, pk):
    envio = get_object_or_404(EnvioRO, pk=pk)
    qs = Operacion.objects.select_related("sala", "cajero").filter(
        estado=EstadoOperacion.REGISTRADA, supera_umbral_normativo=True,
        fecha_hora__date__gte=envio.desde, fecha_hora__date__lte=envio.hasta).order_by("fecha_hora")
    contenido = libro_ro(qs, f"{envio} · generado {timezone.localtime(envio.generado_en):%d/%m/%Y %H:%M}",
                         settings.EMPRESA_NOMBRE)
    r = HttpResponse(contenido, content_type=XLSX)
    r["Content-Disposition"] = f'attachment; filename="RO_{envio.destinatario}_{envio.desde:%Y%m%d}_{envio.hasta:%Y%m%d}.xlsx"'
    return r


@rol_requerido(*CONSULTA_CUMPLIMIENTO)
def envio_constancia(request, pk):
    envio = get_object_or_404(EnvioRO, pk=pk)
    return servir_archivo(envio.constancia, f"constancia_RO_{envio.desde:%Y%m%d}")


# --- Alertas ---------------------------------------------------------------

@rol_requerido(*CONSULTA_CUMPLIMIENTO)
def alertas(request):
    estado = request.GET.get("estado", EstadoAlerta.NUEVA)
    qs = Alerta.objects.select_related("cliente", "operacion")
    if estado:
        qs = qs.filter(estado=estado)
    if request.method == "POST" and request.user.es_oficial:
        alerta = get_object_or_404(Alerta, pk=request.POST.get("alerta"))
        decision = request.POST.get("decision")
        if decision == "escalar":
            inusual = OperacionInusual.objects.create(
                sala=alerta.operacion.sala if alerta.operacion else request.user.sala or _primera_sala(),
                detectado_por="Sistema de alertas", cargo_detector="Sistema RO", reportado_por=request.user,
                cliente=alerta.cliente, operacion=alerta.operacion,
                tipo_operacion=alerta.operacion.get_tipo_display() if alerta.operacion else "—",
                monto=alerta.operacion.monto if alerta.operacion else None,
                moneda=alerta.operacion.moneda if alerta.operacion else "PEN",
                descripcion_hechos=alerta.descripcion, senales_alerta=alerta.get_tipo_display(),
                recibido_en=timezone.now())
            inusual.alertas.add(alerta)
            alerta.estado = EstadoAlerta.ESCALADA
            messages.success(request, f"Escalada como operación inusual {inusual.codigo}.")
        else:
            alerta.estado = EstadoAlerta.DESCARTADA
            messages.success(request, "Alerta revisada.")
        alerta.revisada_por = request.user
        alerta.revisada_en = timezone.now()
        alerta.comentario = request.POST.get("comentario", "")
        alerta.save()
        return redirect(f"{request.path}?estado={estado}")
    pagina = Paginator(qs, 30).get_page(request.GET.get("page"))
    return render(request, "operaciones/alertas.html", {"pagina": pagina, "estado": estado,
                                                        "estados": EstadoAlerta.choices})


def _primera_sala():
    from core.models import Sala
    return Sala.objects.first()


# --- Operaciones inusuales (Título VIII) -----------------------------------

@rol_requerido(*CAJA)
def inusual_nueva(request):
    inicial = {"detectado_por": request.user.get_full_name() or request.user.username,
               "cargo_detector": request.user.get_rol_display(), "sala": request.user.sala_id,
               "fecha_hora_deteccion": timezone.localtime().replace(second=0, microsecond=0)}
    if request.GET.get("operacion"):
        op = get_object_or_404(Operacion, pk=request.GET["operacion"])
        inicial.update({"cliente": op.cliente_id, "tipo_operacion": op.get_modalidad_display(), "monto": op.monto,
                        "moneda": op.moneda, "medio_pago": op.medio_pago, "sala": op.sala_id,
                        "origen_fondos": op.get_origen_fondos_display()})
    form = InusualForm(request.POST or None, request.FILES or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        inusual = form.save(commit=False)
        inusual.reportado_por = request.user
        if request.GET.get("operacion"):
            inusual.operacion_id = int(request.GET["operacion"])
        inusual.save()

        # Notificar por correo al OC y empresa/sala según configuración
        try:
            from core.models import ConfiguracionSistema, enviar_notificacion_email
            cfg = ConfiguracionSistema.get_solo()
            if cfg.smtp_activo and cfg.notificar_inusuales:
                enviar_notificacion_email(
                    asunto=f"Reporte Inusual {inusual.codigo} · {inusual.sala}",
                    cuerpo=(
                        f"Se ha registrado un nuevo reporte interno de Operación Inusual.\n\n"
                        f"Código: {inusual.codigo}\n"
                        f"Sala: {inusual.sala}\n"
                        f"Detectado por: {inusual.detectado_por} ({inusual.cargo_detector})\n"
                        f"Fecha detección: {timezone.localtime(inusual.fecha_hora_deteccion):%d/%m/%Y %H:%M}\n"
                        f"Cliente: {inusual.cliente or 'No identificado / Anónimo'}\n"
                        f"Señales de alerta:\n{inusual.senales_alerta}\n\n"
                        f"Descripción de hechos:\n{inusual.descripcion_hechos}\n\n"
                        f"CANAL RESERVADO (Art. 42): Mantener reserva absoluta del reporte."
                    ),
                    sala=inusual.sala,
                )
        except Exception:
            pass

        messages.success(request, f"Reporte {inusual.codigo} enviado al Oficial de Cumplimiento por canal reservado. "
                                  "No comente nada al cliente (Art. 42).")
        return redirect("dashboard")
    return render(request, "operaciones/inusual_form.html", {"form": form})


@rol_requerido(*CONSULTA_CUMPLIMIENTO)
def inusuales(request):
    conclusion = request.GET.get("conclusion", "")
    qs = OperacionInusual.objects.select_related("sala", "cliente")
    if conclusion:
        qs = qs.filter(conclusion=conclusion)
    return render(request, "operaciones/inusuales.html", {
        "inusuales": qs[:200], "conclusion": conclusion, "conclusiones": ConclusionInusual.choices})


@rol_requerido(*CONSULTA_CUMPLIMIENTO)
def inusual_detalle(request, pk):
    oi = get_object_or_404(OperacionInusual.objects.select_related("sala", "cliente", "operacion"), pk=pk)
    if request.user.es_oficial and not oi.recibido_en:
        oi.recibido_en = timezone.now()
        oi.save(update_fields=["recibido_en"])
    form = CalificacionForm(request.POST or None, request.FILES or None, instance=oi)
    if request.method == "POST" and request.user.es_oficial and form.is_valid():
        obj = form.save(commit=False)
        if obj.conclusion != ConclusionInusual.EN_ANALISIS and not obj.calificada_en:
            obj.calificada_en = timezone.now()
        obj.save()
        if obj.ros_pendiente:
            messages.warning(request, f"Calificada como sospechosa: envíe el ROS por ROSEL/SISDEL antes del "
                                      f"{timezone.localtime(obj.plazo_ros):%d/%m/%Y %H:%M} (Art. 41.1).")
        else:
            messages.success(request, "Análisis guardado exitosamente.")
        return redirect("inusual_detalle", pk=pk)
    return render(request, "operaciones/inusual_detalle.html", {"oi": oi, "form": form})


@rol_requerido(*CONSULTA_CUMPLIMIENTO)
def inusual_expediente_ros(request, pk):
    oi = get_object_or_404(OperacionInusual.objects.select_related("sala", "sala__empresa", "cliente"), pk=pk)
    det = timezone.localtime(oi.fecha_hora_deteccion)
    emp = oi.sala.empresa if oi.sala and oi.sala.empresa else None
    d = {
        "codigo": oi.codigo,
        "ruc": emp.ruc if emp else "—",
        "codigo_uif": emp.codigo_uif if emp else "—",
        "oficial": request.user.get_full_name() or request.user.username,
        "sala": str(oi.sala),
        "fecha_deteccion": f"{det:%d/%m/%Y %H:%M}",
        "cliente_nombre": oi.cliente.nombre_completo if oi.cliente else (oi.cliente_no_identificado or "No identificado"),
        "cliente_doc": f"{oi.cliente.tipo_documento} {oi.cliente.numero_documento}" if oi.cliente else "—",
        "cliente_nacionalidad": oi.cliente.nacionalidad if oi.cliente else "—",
        "cliente_ocupacion": oi.cliente.ocupacion if oi.cliente else "—",
        "cliente_pep": oi.cliente.get_condicion_pep_display() if oi.cliente else "—",
        "monto": f"{oi.moneda} {oi.monto:,.2f}" if oi.monto else "Sin monto específico",
        "modalidad": f"{oi.tipo_operacion} · {oi.get_medio_pago_display() or oi.forma_pago or 'Efectivo'}",
        "hechos": oi.descripcion_hechos,
        "senales": oi.senales_alerta,
        "evidencias": oi.evidencia_descripcion or ("Archivo adjunto" if oi.evidencia else "Sin evidencia fílmica adicional"),
        "analisis": oi.analisis,
        "argumentos": oi.argumentos,
        "acciones": oi.acciones,
        "calificada_en": f"{timezone.localtime(oi.calificada_en):%d/%m/%Y %H:%M}" if oi.calificada_en else "Pendiente",
        "plazo_ros": f"{timezone.localtime(oi.plazo_ros):%d/%m/%Y %H:%M}" if oi.plazo_ros else "Dentro de 24 horas",
        "numero_ros": oi.numero_ros or "Pendiente de asignación SISDEL",
        "ros_enviado_en": f"{timezone.localtime(oi.ros_enviado_en):%d/%m/%Y %H:%M}" if oi.ros_enviado_en else "Pendiente de remisión",
    }
    empresa_nombre = emp.razon_social if emp else settings.EMPRESA_NOMBRE
    return respuesta_docx(formatos.expediente_ros(empresa_nombre, d), f"Expediente_ROS_{oi.codigo}.docx")


@rol_requerido(*CONSULTA_CUMPLIMIENTO)
def inusual_constancia_ros(request, pk):
    oi = get_object_or_404(OperacionInusual, pk=pk)
    return servir_archivo(oi.constancia_ros, f"constancia_ROS_{oi.codigo}")


@rol_requerido(*CONSULTA_CUMPLIMIENTO)
def inusual_anexo_viii(request, pk):
    oi = get_object_or_404(OperacionInusual.objects.select_related("sala", "sala__empresa", "cliente"), pk=pk)
    det = timezone.localtime(oi.fecha_hora_deteccion)
    d = {
        "codigo": oi.codigo,
        "deteccion": f"{det:%d/%m/%Y %H:%M} · {oi.sala}",
        "detector": f"{oi.detectado_por} – {oi.cargo_detector}",
        "cliente": str(oi.cliente) if oi.cliente else oi.cliente_no_identificado,
        "operacion": f"{oi.tipo_operacion} · {oi.monto or ''} {oi.moneda} · {oi.get_medio_pago_display() or ''} "
                     f"· {oi.forma_pago}",
        "hechos": oi.descripcion_hechos, "senales": oi.senales_alerta,
        "realizada": "Realizada" if oi.realizada else "Intentada",
        "evidencia": oi.evidencia_descripcion,
        "recibido": f"{timezone.localtime(oi.recibido_en):%d/%m/%Y %H:%M}" if oi.recibido_en else "",
        "analisis": oi.analisis, "argumentos": oi.argumentos, "acciones": oi.acciones,
        "conclusion": {"NO_SOSPECHOSA": "No sospechosa (con argumentos)", "SOSPECHOSA": "Sospechosa"}.get(
            oi.conclusion),
        "ros": f"{oi.numero_ros} · {timezone.localtime(oi.ros_enviado_en):%d/%m/%Y}" if oi.ros_enviado_en else "",
    }
    empresa = oi.sala.empresa.razon_social if oi.sala and oi.sala.empresa else settings.EMPRESA_NOMBRE
    return respuesta_docx(formatos.anexo_viii(empresa, d), f"Anexo_VIII_{oi.codigo}.docx")


@rol_requerido(*CONSULTA_CUMPLIMIENTO)
def inusual_evidencia(request, pk):
    oi = get_object_or_404(OperacionInusual, pk=pk)
    return servir_archivo(oi.evidencia, f"evidencia_{oi.codigo}")


# --- Modo Contingencia Offline (Anexo VII · Art. 32.5) ----------------------

def procesar_lote_contingencia(operaciones_datos, usuario_responsable):
    """
    Procesa una lista de diccionarios con operaciones registradas en contingencia (offline).
    Valida e inserta clientes y operaciones en el sistema central.
    """
    from core.models import Sala
    creadas = []
    errores = []

    for idx, item in enumerate(operaciones_datos, start=1):
        try:
            doc_tipo = (item.get("cliente_tipo_documento") or "DNI").strip().upper()
            doc_num = (item.get("cliente_numero_documento") or "").strip().upper()
            if not doc_num:
                errores.append(f"Registro #{idx}: Falta el número de documento del cliente.")
                continue

            nombres = (item.get("cliente_nombres") or "").strip().upper() or "CLIENTE"
            ape_pat = (item.get("cliente_apellido_paterno") or "").strip().upper() or "CONTINGENCIA"
            ape_mat = (item.get("cliente_apellido_materno") or "").strip().upper()

            fecha_nac = None
            if item.get("cliente_fecha_nacimiento"):
                try:
                    fecha_nac = datetime.strptime(item["cliente_fecha_nacimiento"], "%Y-%m-%d").date()
                except Exception:
                    pass
            if not fecha_nac:
                fecha_nac = date(1990, 1, 1)

            cliente, _ = Cliente.objects.get_or_create(
                tipo_documento=doc_tipo,
                numero_documento=doc_num,
                defaults={
                    "nombres": nombres,
                    "apellido_paterno": ape_pat,
                    "apellido_materno": ape_mat,
                    "fecha_nacimiento": fecha_nac,
                    "nacionalidad": (item.get("cliente_nacionalidad") or "PERUANA").strip().upper(),
                    "domicilio": (item.get("cliente_domicilio") or "Declarado en contingencia").strip(),
                    "telefono": (item.get("cliente_telefono") or "999999999").strip(),
                    "ocupacion": (item.get("cliente_ocupacion") or "Particular").strip(),
                    "estado_civil": "SOLTERO",
                    "creado_por": usuario_responsable,
                }
            )

            sala = None
            sala_val = item.get("sala_id") or item.get("sala")
            if sala_val:
                sala = Sala.objects.filter(Q(pk=sala_val) | Q(nombre__icontains=str(sala_val))).first()
            if not sala and usuario_responsable.sala:
                sala = usuario_responsable.sala
            if not sala:
                sala = Sala.objects.filter(activa=True).first()

            fh_str = item.get("fecha_hora")
            if fh_str:
                try:
                    if "T" in fh_str:
                        fh = datetime.fromisoformat(fh_str)
                    else:
                        fh = datetime.strptime(fh_str, "%Y-%m-%d %H:%M")
                    if timezone.is_naive(fh):
                        fh = timezone.make_aware(fh)
                except Exception:
                    fh = timezone.now()
            else:
                fh = timezone.now()

            monto_str = str(item.get("monto", "0")).replace(",", "").strip()
            monto = Decimal(monto_str)
            if monto <= 0:
                errores.append(f"Registro #{idx} ({doc_num}): El monto debe ser mayor a 0.")
                continue

            tipo_op = item.get("tipo") or "CANJE"
            mapeo_modalidades = {
                "TRAGAMONEDAS": "TICKET_DINERO",
                "CASINO_RULETA": "FICHAS_DINERO",
                "CASINO_CARTAS": "FICHAS_DINERO",
                "CASINO_DADOS": "FICHAS_DINERO",
                "OTRO": "OTRO",
                "EFECTIVO": "DINERO_FICHAS",
                "DINERO_FICHAS": "DINERO_FICHAS",
                "FICHAS_DINERO": "FICHAS_DINERO",
                "TICKET_DINERO": "TICKET_DINERO",
                "PREMIO": "PREMIO",
            }
            modalidad_raw = (item.get("modalidad") or "DINERO_FICHAS").strip().upper()
            modalidad_op = mapeo_modalidades.get(modalidad_raw, "DINERO_FICHAS")
            if tipo_op == "PREMIO":
                modalidad_op = "PREMIO"

            mp_raw = (item.get("medio_pago") or "EFECTIVO").strip().upper()
            mapeo_medio_pago = {
                "TARJETA_DEBITO": "TARJETA",
                "TARJETA_CREDITO": "TARJETA",
                "YAPE": "PASARELA",
                "PLIN": "PASARELA",
            }
            medio_pago = mapeo_medio_pago.get(mp_raw, mp_raw)
            if medio_pago not in ("EFECTIVO", "TARJETA", "TRANSFERENCIA", "CHEQUE", "PASARELA", "FICHAS", "TICKET", "ESPECIE", "OTRO"):
                medio_pago = "EFECTIVO"

            num_cuenta = (item.get("numero_cuenta") or "").strip()
            entidad_fin = (item.get("entidad_financiera") or "").strip()
            if medio_pago in ("TARJETA", "TRANSFERENCIA", "CHEQUE", "PASARELA") and not num_cuenta:
                num_cuenta = "Registro en contingencia"

            tipo_promocion = (item.get("tipo_promocion") or "").strip().upper()
            if not tipo_promocion and tipo_op == "PREMIO":
                tipo_promocion = "SORTEO"
            nombre_promocion = (item.get("nombre_promocion") or "").strip()
            descripcion_premio = (item.get("descripcion_premio") or "").strip()
            premio_en_especie = item.get("premio_en_especie", False) in (True, "true", "True", "1", 1)

            op = Operacion(
                cliente=cliente,
                sala=sala,
                tipo=tipo_op,
                modalidad=modalidad_op,
                fecha_hora=fh,
                lugar=(item.get("lugar") or "Caja Contingencia").strip(),
                monto=monto,
                moneda=(item.get("moneda") or "PEN").strip().upper(),
                medio_pago=medio_pago,
                entidad_financiera=entidad_fin,
                numero_cuenta=num_cuenta,
                origen_fondos=item.get("origen_fondos") or ("PREMIO" if tipo_op == "PREMIO" else "AHORRO"),
                origen_fondos_detalle=item.get("origen_fondos_detalle", ""),
                a_favor_propio=item.get("a_favor_propio", True) in (True, "true", "True", "1", 1),
                beneficiario_tipo=item.get("beneficiario_tipo") or "PN",
                beneficiario_nombre=item.get("beneficiario_nombre", ""),
                beneficiario_documento=item.get("beneficiario_documento", ""),
                tipo_promocion=tipo_promocion,
                nombre_promocion=nombre_promocion,
                descripcion_premio=descripcion_premio,
                premio_en_especie=premio_en_especie,
                contingencia=True,
                observacion=(item.get("observacion") or "").strip() or "Digitalizada desde contingencia (Anexo VII)"
            )

            op = services.registrar_operacion(op, usuario_responsable)
            creadas.append({
                "id": op.pk,
                "correlativo": op.correlativo,
                "cliente": op.cliente_nombre,
                "cliente_documento": f"{op.cliente_tipo_documento} {op.cliente_numero_documento}",
                "monto": float(op.monto),
                "moneda": op.moneda,
                "estado": op.get_estado_display(),
                "es_premio": op.es_premio,
                "nombre_promocion": op.nombre_promocion,
                "descripcion_premio": op.descripcion_premio,
                "tiene_acta": bool(op.acta_entrega),
            })
        except Exception as e:
            errores.append(f"Registro #{idx} ({item.get('cliente_numero_documento', '?')}): {str(e)}")

    return creadas, errores


@rol_requerido(*CAJA)
def contingencia_terminal(request):
    """Muestra la interfaz del terminal de contingencia en línea o para operar."""
    from core.models import Sala
    salas = Sala.objects.filter(activa=True)
    if request.user.sala_id and not request.user.is_superuser:
        salas = salas.filter(pk=request.user.sala_id)
    return render(request, "operaciones/contingencia.html", {
        "salas": salas,
        "cajero": request.user,
    })


@csrf_exempt
def api_sincronizar_contingencia(request):
    """
    Endpoint para que la página HTML offline sincronice su lote de operaciones
    directamente contra el servidor central cuando se restablece la conexión.
    """
    if request.method != "POST":
        return JsonResponse({"status": "error", "message": "Método no permitido"}, status=405)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except Exception:
        return JsonResponse({"status": "error", "message": "JSON inválido"}, status=400)

    usuario = request.user if request.user.is_authenticated else None
    if not usuario:
        username = data.get("usuario")
        password = data.get("password")
        if username and password:
            usuario = authenticate(request, username=username, password=password)

    if not usuario:
        return JsonResponse({
            "status": "error",
            "message": "Credenciales inválidas. Debe ingresar usuario y contraseña autorizados de caja."
        }, status=401)

    operaciones = data.get("operaciones", [])
    if not operaciones:
        return JsonResponse({"status": "error", "message": "No se enviaron operaciones para sincronizar."}, status=400)

    creadas, errores = procesar_lote_contingencia(operaciones, usuario)

    return JsonResponse({
        "status": "ok",
        "total_procesadas": len(operaciones),
        "total_creadas": len(creadas),
        "total_errores": len(errores),
        "creadas": creadas,
        "errores": errores,
    })


@rol_requerido(*CAJA)
def importar_contingencia(request):
    """Vista web para cargar un archivo JSON o CSV de contingencia exportado offline."""
    creadas = []
    errores = []

    if request.method == "POST" and request.FILES.get("archivo"):
        archivo = request.FILES["archivo"]
        nombre = archivo.name.lower()
        contenido = archivo.read().decode("utf-8-sig", errors="replace")

        operaciones_datos = []
        if nombre.endswith(".json"):
            try:
                operaciones_datos = json.loads(contenido)
                if isinstance(operaciones_datos, dict) and "operaciones" in operaciones_datos:
                    operaciones_datos = operaciones_datos["operaciones"]
            except Exception as e:
                errores.append(f"Error al leer el archivo JSON: {e}")
        elif nombre.endswith(".csv"):
            lector = csv.DictReader(io.StringIO(contenido))
            for fila in lector:
                operaciones_datos.append(fila)
        else:
            errores.append("Formato no compatible. Suba un archivo .json o .csv de contingencia.")

        if operaciones_datos:
            creadas, errs = procesar_lote_contingencia(operaciones_datos, request.user)
            errores.extend(errs)
            if creadas:
                messages.success(request, f"¡Se sincronizaron exitosamente {len(creadas)} operaciones de contingencia (Anexo VII)!")
            if errores:
                messages.warning(request, f"Se presentaron {len(errores)} observaciones durante la importación.")

    # Premios registrados en contingencia que aún no tienen su acta de entrega firmada escaneada
    premios_pendientes = Operacion.objects.filter(
        contingencia=True,
        tipo=TipoOperacion.PREMIO,
        acta_entrega="",
    ).select_related("cliente", "sala").order_by("-fecha_hora")[:30]

    return render(request, "operaciones/importar_contingencia.html", {
        "creadas": creadas,
        "errores": errores,
        "premios_pendientes": premios_pendientes,
    })
