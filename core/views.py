import io
import json
import os
import zipfile
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import formatos
from .forms import CargaListaForm, ListaVigilanciaForm, ParametroMensualForm, PlantillaForm, SalaForm
from .models import ListaVigilancia, ParametroMensual, PlantillaFormato, Rol, Sala
from .permisos import CUMPLIMIENTO, rol_requerido, servir_archivo

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def respuesta_docx(contenido: bytes, nombre: str) -> HttpResponse:
    r = HttpResponse(contenido, content_type=DOCX)
    r["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return r


@login_required
def dashboard(request):
    from clientes.models import Cliente, DeclaracionCliente
    from operaciones.models import (Alerta, ConclusionInusual, EstadoOperacion, Operacion,
                                    OperacionInusual)
    from personal.models import Colaborador
    from core.models import Empresa

    hoy = timezone.localdate()
    empresa_id = request.GET.get("empresa")
    empresa_actual = None
    empresas = Empresa.objects.filter(activa=True)
    if empresa_id:
        try:
            empresa_actual = Empresa.objects.get(pk=empresa_id)
        except Empresa.DoesNotExist:
            pass

    ops_hoy = Operacion.objects.filter(fecha_hora__date=hoy).exclude(estado=EstadoOperacion.RECHAZADA)
    if request.user.rol in (Rol.CAJERO, Rol.SUPERVISOR) and request.user.sala_id and not request.user.is_superuser:
        ops_hoy = ops_hoy.filter(sala=request.user.sala)
    elif empresa_actual:
        ops_hoy = ops_hoy.filter(sala__empresa=empresa_actual)

    resumen_hoy = ops_hoy.aggregate(n=Count("id"), total=Sum("monto_pen"),
                                    normativas=Count("id", filter=Q(supera_umbral_normativo=True)))
    inicio_mes = hoy.replace(day=1)
    serie = []
    for i in range(13, -1, -1):
        d = hoy - timedelta(days=i)
        serie.append({"dia": d, "total": 0})
    totales_qs = Operacion.objects.filter(fecha_hora__date__gte=hoy - timedelta(days=13)).exclude(estado=EstadoOperacion.RECHAZADA)
    if request.user.rol in (Rol.CAJERO, Rol.SUPERVISOR) and request.user.sala_id and not request.user.is_superuser:
        totales_qs = totales_qs.filter(sala=request.user.sala)
    elif empresa_actual:
        totales_qs = totales_qs.filter(sala__empresa=empresa_actual)

    totales = dict(totales_qs.values("fecha_hora__date").annotate(t=Sum("monto_pen")).values_list("fecha_hora__date", "t"))
    for punto in serie:
        punto["total"] = float(totales.get(punto["dia"], 0) or 0)
    maximo = max([p["total"] for p in serie] + [1])
    for punto in serie:
        punto["pct"] = round(punto["total"] / maximo * 100)

    clientes_activos = Cliente.objects.filter(operaciones__fecha_hora__date__gte=hoy - timedelta(days=365)).distinct()
    dj_vencidas = [c for c in clientes_activos.prefetch_related("declaraciones")[:500] if not c.dj_vigente]
    colaboradores = Colaborador.objects.filter(comprendido=True).filter(
        Q(fecha_cese__isnull=True) | Q(fecha_cese__gte=hoy)).prefetch_related("declaraciones")
    if empresa_actual:
        colaboradores = colaboradores.filter(sala__empresa=empresa_actual)
    personal_pendiente = [c for c in colaboradores if not c.al_dia]

    pendientes_qs = Operacion.objects.filter(estado__in=[EstadoOperacion.PENDIENTE, EstadoOperacion.BLOQUEADA]).select_related("sala", "cliente")
    if request.user.rol in (Rol.CAJERO, Rol.SUPERVISOR) and request.user.sala_id and not request.user.is_superuser:
        pendientes_qs = pendientes_qs.filter(sala=request.user.sala)
    elif empresa_actual:
        pendientes_qs = pendientes_qs.filter(sala__empresa=empresa_actual)

    # Analítica ejecutiva del mes (para Gerencia y Oficial/Admin)
    ops_mes = Operacion.objects.filter(fecha_hora__date__gte=inicio_mes).exclude(estado=EstadoOperacion.RECHAZADA)
    if request.user.rol in (Rol.CAJERO, Rol.SUPERVISOR) and request.user.sala_id and not request.user.is_superuser:
        ops_mes = ops_mes.filter(sala=request.user.sala)
    elif empresa_actual:
        ops_mes = ops_mes.filter(sala__empresa=empresa_actual)

    resumen_mes = ops_mes.aggregate(
        n=Count("id"),
        total=Sum("monto_pen"),
        canjes_n=Count("id", filter=Q(tipo="CANJE")),
        canjes_total=Sum("monto_pen", filter=Q(tipo="CANJE")),
        premios_n=Count("id", filter=Q(tipo="PREMIO")),
        premios_total=Sum("monto_pen", filter=Q(tipo="PREMIO")),
        normativas=Count("id", filter=Q(supera_umbral_normativo=True)),
    )
    resumen_mes["ticket_promedio"] = (
        (resumen_mes["total"] or 0) / resumen_mes["n"] if resumen_mes["n"] else 0
    )

    por_sala = list(
        ops_mes.values("sala__nombre")
        .annotate(
            n=Count("id"),
            total=Sum("monto_pen"),
            premios_total=Sum("monto_pen", filter=Q(tipo="PREMIO")),
        )
        .order_by("-total")[:8]
    )
    max_sala = max([float(s["total"] or 0) for s in por_sala] + [1])
    for s in por_sala:
        s["pct"] = round(float(s["total"] or 0) / max_sala * 100)

    clientes_por_aprobar = Cliente.objects.filter(regimen="REFORZADO", aprobado_en__isnull=True).order_by("-creado_en")
    clientes_riesgo = {
        "total": Cliente.objects.count(),
        "pep": Cliente.objects.exclude(condicion_pep="NO").count(),
        "reforzado": Cliente.objects.filter(regimen="REFORZADO").count(),
        "no_residentes": Cliente.objects.filter(es_residente=False).count(),
    }

    ctx = {
        "hoy": hoy,
        "resumen_hoy": resumen_hoy,
        "resumen_mes": resumen_mes,
        "por_sala": por_sala,
        "clientes_por_aprobar": clientes_por_aprobar[:6],
        "clientes_riesgo": clientes_riesgo,
        "serie": serie,
        "parametro_mes": ParametroMensual.objects.filter(periodo=inicio_mes).first(),
        "pendientes": pendientes_qs[:8],
        "alertas_nuevas": Alerta.objects.filter(estado="NUEVA").count(),
        "alertas_criticas": Alerta.objects.filter(estado="NUEVA", criticidad__in=["ALTA", "CRITICA"])
                                          .select_related("cliente")[:6],
        "inusuales_abiertas": OperacionInusual.objects.filter(conclusion=ConclusionInusual.EN_ANALISIS).count(),
        "inusuales_vencidas": [o for o in OperacionInusual.objects.filter(conclusion=ConclusionInusual.EN_ANALISIS)
                               if o.plazo_vencido],
        "ros_pendientes": OperacionInusual.objects.filter(conclusion=ConclusionInusual.SOSPECHOSA,
                                                          ros_enviado_en__isnull=True).count(),
        "dj_vencidas": len(dj_vencidas),
        "dj_vencidas_lista": dj_vencidas[:6],
        "personal_pendiente": len(personal_pendiente),
        "personal_total": colaboradores.count(),
        "reforzado_sin_aprobar": Cliente.objects.filter(regimen="REFORZADO", aprobado_en__isnull=True).count(),
        "dj_subidas_mes": DeclaracionCliente.objects.filter(subido_en__date__gte=inicio_mes).count(),
        "empresas": empresas,
        "empresa_actual": empresa_actual,
    }
    return render(request, "core/dashboard.html", ctx)


# --- Centro de formatos ----------------------------------------------------

FORMATOS_EN_BLANCO = {
    "anexo-ii": ("Anexo II – Informe Anual del Oficial de Cumplimiento (IAOC)", "Directorio / SBS · Art. 16"),
    "anexo-iii": ("Anexo III – Información adicional de conocimiento del cliente", "Clientes · Art. 18.2"),
    "anexo-iv": ("Anexo IV – DJ de directores y trabajadores", "Personal · Art. 25.2"),
    "anexo-v": ("Anexo V – DJ de recepción del Manual y del Código", "Personal · Disp. final 2ª"),
    "anexo-vii": ("Anexo VII – RO de contingencia", "Caja · Art. 32.5"),
    "anexo-viii": ("Anexo VIII – Reporte interno de operación inusual", "Sala · Art. 38.2"),
    "acta-premio": ("Acta de Entrega y Recepción de Premio (Art. 33.2 · Sorteos/Promociones)", "Premios y Sorteos · Ex-REGAP"),
}


@login_required
def centro_formatos(request):
    plantillas = PlantillaFormato.objects.filter(vigente=True)
    return render(request, "core/formatos.html", {
        "formatos": FORMATOS_EN_BLANCO, "plantillas": plantillas,
        "form": PlantillaForm() if request.user.es_oficial else None,
    })


@login_required
def descargar_formato(request, codigo):
    if codigo == "anexo-ii":
        return informe_anual_iaoc_descargar(request)
    empresa = settings.EMPRESA_NOMBRE
    if hasattr(request.user, "sala") and request.user.sala and request.user.sala.empresa:
        empresa = request.user.sala.empresa.razon_social
    generadores = {
        "anexo-iii": lambda: formatos.anexo_iii(empresa),
        "anexo-iv": lambda: formatos.anexo_iv(empresa),
        "anexo-v": lambda: formatos.anexo_v(empresa, settings.MANUAL_VERSION),
        "anexo-vii": lambda: formatos.anexo_vii(
            empresa, request.user.sala.nombre if request.user.sala_id else "", copias=5),
        "anexo-viii": lambda: formatos.anexo_viii(empresa),
        "acta-premio": lambda: formatos.acta_entrega_premio(empresa),
    }
    if codigo not in generadores:
        raise Http404
    return respuesta_docx(generadores[codigo](), f"{codigo}.docx")


@rol_requerido(*CUMPLIMIENTO, Rol.GERENCIA, Rol.AUDITOR)
def informe_anual_iaoc_descargar(request):
    """Genera el Informe Anual del Oficial de Cumplimiento (IAOC) prellenado con datos del año."""
    from clientes.models import Cliente
    from operaciones.models import Operacion, OperacionInusual, EnvioRO, Alerta, ConclusionInusual
    from personal.models import Colaborador, Capacitacion, AsistenciaCapacitacion
    from .models import Empresa, Sala

    anio_actual = timezone.localdate().year
    try:
        anio = int(request.GET.get("anio", anio_actual))
    except (ValueError, TypeError):
        anio = anio_actual
    empresa_id = request.GET.get("empresa")

    empresa = None
    if empresa_id:
        empresa = Empresa.objects.filter(pk=empresa_id).first()
    if not empresa:
        empresa = Empresa.objects.first()

    emp_nombre = empresa.razon_social if empresa else settings.EMPRESA_NOMBRE
    salas_qs = Sala.objects.filter(activa=True)
    if empresa:
        salas_qs = salas_qs.filter(empresa=empresa)

    total_salas = salas_qs.count()
    agregados_salas = salas_qs.aggregate(m=Sum("numero_maquinas"), me=Sum("numero_mesas"))
    total_maquinas = agregados_salas["m"] or 0
    total_mesas = agregados_salas["me"] or 0
    salas_alto_riesgo = sum(1 for s in salas_qs if s.zona_riesgo_alto_normativa)

    ops_qs = Operacion.objects.filter(fecha_hora__year=anio).exclude(estado="RECHAZADA")
    if empresa:
        ops_qs = ops_qs.filter(sala__empresa=empresa)
    resumen_ops = ops_qs.aggregate(n=Count("id"), t=Sum("monto_pen"), norm=Count("id", filter=Q(supera_umbral_normativo=True)))

    envios_ro = EnvioRO.objects.filter(desde__year=anio).count()
    clientes_qs = Cliente.objects.all()
    total_clientes = clientes_qs.count()
    clientes_reforzados = clientes_qs.filter(regimen="REFORZADO").count()
    dj_clientes_vigentes = sum(1 for c in clientes_qs.prefetch_related("declaraciones") if c.dj_vigente)

    colabs_qs = Colaborador.objects.filter(comprendido=True).filter(Q(fecha_cese__isnull=True) | Q(fecha_cese__year__gte=anio))
    if empresa:
        colabs_qs = colabs_qs.filter(Q(sala__empresa=empresa) | Q(sala__isnull=True))
    total_colabs = colabs_qs.count()
    colabs_al_dia = sum(1 for c in colabs_qs.prefetch_related("declaraciones") if c.al_dia)
    puestos_sensibles_ok = sum(1 for c in colabs_qs.filter(puesto_sensible=True).prefetch_related("declaraciones") if c.antecedentes_completos)

    caps_qs = Capacitacion.objects.filter(fecha__year=anio)
    if empresa:
        caps_qs = caps_qs.filter(Q(empresa=empresa) | Q(empresa__isnull=True))
    total_caps = caps_qs.count()
    asistencias_qs = AsistenciaCapacitacion.objects.filter(capacitacion__in=caps_qs, asistio=True)
    total_asistentes_cap = asistencias_qs.count()
    total_aprobados_cap = asistencias_qs.filter(aprobado=True).count()
    pct_aprobacion = (total_aprobados_cap / total_asistentes_cap * 100) if total_asistentes_cap else 100.0

    inusuales_qs = OperacionInusual.objects.filter(fecha_hora_deteccion__year=anio)
    if empresa:
        inusuales_qs = inusuales_qs.filter(sala__empresa=empresa)
    total_inusuales = inusuales_qs.count()
    total_ros = inusuales_qs.filter(conclusion=ConclusionInusual.SOSPECHOSA).count()

    alertas_qs = Alerta.objects.filter(creada_en__year=anio)
    total_alertas = alertas_qs.count()
    alertas_descartadas = alertas_qs.filter(estado="DESCARTADA").count()

    stats = {
        "ruc": empresa.ruc if empresa else "—",
        "codigo_uif": empresa.codigo_uif if empresa else "—",
        "oficial": request.user.get_full_name() or request.user.username,
        "total_salas": total_salas,
        "total_maquinas": total_maquinas,
        "total_mesas": total_mesas,
        "salas_alto_riesgo": salas_alto_riesgo,
        "total_operaciones": resumen_ops["n"] or 0,
        "monto_total_pen": float(resumen_ops["t"] or 0),
        "operaciones_normativas": resumen_ops["norm"] or 0,
        "total_envios_ro": envios_ro,
        "total_clientes": total_clientes,
        "clientes_reforzados": clientes_reforzados,
        "dj_clientes_vigentes": dj_clientes_vigentes,
        "total_colaboradores": total_colabs,
        "colaboradores_al_dia": colabs_al_dia,
        "puestos_sensibles_ok": puestos_sensibles_ok,
        "capacitaciones_anio": total_caps,
        "total_asistentes_cap": total_asistentes_cap,
        "pct_aprobacion_cap": pct_aprobacion,
        "total_alertas": total_alertas,
        "alertas_descartadas": alertas_descartadas,
        "total_inusuales": total_inusuales,
        "total_ros": total_ros,
    }
    contenido = formatos.informe_anual_iaoc(emp_nombre, anio, stats)
    return respuesta_docx(contenido, f"IAOC_{emp_nombre.replace(' ', '_')}_{anio}.docx")


@rol_requerido(Rol.OFICIAL, Rol.ADMINISTRADOR)
def descargar_respaldo_sistema(request):
    """
    Art. 35.1: Conservación de registros por 5 años.
    Genera un archivo comprimido .zip que contiene:
    1. La base de datos (db.sqlite3 o volcado).
    2. Todo el contenido de la carpeta MEDIA_ROOT (evidencias, actas, fotos, constancias firmadas).
    3. Manifiesto JSON de auditoría con fecha y usuario solicitante.
    """
    mem_zip = io.BytesIO()
    ahora = timezone.localtime()

    with zipfile.ZipFile(mem_zip, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        db_path = settings.BASE_DIR / "db.sqlite3"
        if os.path.exists(db_path):
            zf.write(db_path, arcname="database/db.sqlite3")

        media_root = Path(settings.MEDIA_ROOT)
        archivos_count = 0
        if media_root.exists():
            for root, _, files in os.walk(media_root):
                for file in files:
                    full_path = Path(root) / file
                    rel_path = full_path.relative_to(media_root)
                    zf.write(full_path, arcname=f"media/{rel_path}")
                    archivos_count += 1

        manifiesto = {
            "sistema": "Sistema PLAFT – Corporación Gaming",
            "version_manual": settings.MANUAL_VERSION,
            "generado_en": ahora.isoformat(),
            "generado_por": f"{request.user.username} ({request.user.get_rol_display()})",
            "base_legal": "Art. 35.1 Res. SBS N° 01015-2026 (Custodia legal de 5 años)",
            "total_archivos_media": archivos_count,
        }
        zf.writestr("MANIFIESTO_RESPALDO.json", json.dumps(manifiesto, indent=2, ensure_ascii=False))

    mem_zip.seek(0)
    response = HttpResponse(mem_zip.getvalue(), content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="Backup_PLAFT_{ahora:%Y%m%d_%H%M}.zip"'
    return response


@rol_requerido(*CUMPLIMIENTO)
def plantilla_subir(request):
    form = PlantillaForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            plantilla = form.save(commit=False)
            plantilla.subido_por = request.user
            PlantillaFormato.objects.filter(tipo=plantilla.tipo, vigente=True).update(vigente=False)
            plantilla.save()
        messages.success(request, "Plantilla publicada. Las versiones anteriores quedaron como históricas.")
    elif request.method == "POST":
        messages.error(request, "Revise el archivo: " + "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect("formatos")


@login_required
def plantilla_descargar(request, pk):
    p = get_object_or_404(PlantillaFormato, pk=pk)
    return servir_archivo(p.archivo, p.nombre)


# --- Parámetros mensuales (tipo de cambio / umbrales) ----------------------

@rol_requerido(*CUMPLIMIENTO, Rol.GERENCIA, Rol.AUDITOR)
def parametros(request):
    form = ParametroMensualForm(request.POST or None,
                                initial={"periodo": timezone.localdate().replace(day=1)})
    if request.method == "POST":
        if not request.user.es_oficial:
            messages.error(request, "Sólo el Oficial de Cumplimiento registra el tipo de cambio (Art. 32.3).")
        elif form.is_valid():
            p = form.save(commit=False)
            p.registrado_por = request.user
            p.save()
            messages.success(request, f"Parámetro de {p.periodo:%m/%Y} registrado. Umbral normativo: "
                                      f"S/ {p.umbral_normativo_pen:,.2f}")
            return redirect("parametros")
    return render(request, "core/parametros.html", {
        "form": form, "parametros": ParametroMensual.objects.select_related("registrado_por")[:24],
    })


@rol_requerido(*CUMPLIMIENTO)
def parametro_editar(request, pk):
    p = get_object_or_404(ParametroMensual, pk=pk)
    form = ParametroMensualForm(request.POST or None, instance=p)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.registrado_por = request.user
        obj.save()
        messages.success(request, f"Parámetro de {obj.periodo:%m/%Y} actualizado.")
        return redirect("parametros")
    return render(request, "core/form_simple.html", {
        "form": form,
        "titulo": f"Editar parámetro {p.periodo:%m/%Y}",
        "subtitulo": "Art. 32.3 · Tipo de cambio promedio SBS",
        "volver": "parametros",
    })


@require_POST
@rol_requerido(*CUMPLIMIENTO)
def parametro_eliminar(request, pk):
    p = get_object_or_404(ParametroMensual, pk=pk)
    periodo = p.periodo
    p.delete()
    messages.success(request, f"Parámetro de {periodo:%m/%Y} eliminado.")
    return redirect("parametros")


# --- Salas (Anexo X) -------------------------------------------------------

@rol_requerido(*CUMPLIMIENTO, Rol.GERENCIA, Rol.AUDITOR)
def salas(request):
    from .models import Empresa
    empresas = Empresa.objects.all()
    lista = Sala.objects.select_related("empresa").all()
    totales = lista.filter(activa=True).aggregate(maquinas=Sum("numero_maquinas"), mesas=Sum("numero_mesas"))
    supuestos = {
        "casino": lista.filter(activa=True, tipo__in=["CASINO", "AMBOS"]).exists(),
        "maquinas_500": (totales["maquinas"] or 0) >= 500,
        "zona": any(s.zona_riesgo_alto_normativa for s in lista.filter(activa=True)),
    }
    return render(request, "core/salas.html", {
        "salas": lista,
        "empresas": empresas,
        "totales": totales,
        "supuestos": supuestos,
    })


@rol_requerido(*CUMPLIMIENTO)
def sala_editar(request, pk=None):
    sala = get_object_or_404(Sala, pk=pk) if pk else None
    form = SalaForm(request.POST or None, instance=sala)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Sala guardada. Recuerde que el Anexo X lo aprueba la Gerencia General.")
        return redirect("salas")
    return render(request, "core/form_simple.html", {
        "form": form, "titulo": "Editar sala" if sala else "Nueva sala",
        "subtitulo": "Anexo X – Registro de salas de juego", "volver": "salas"})


@rol_requerido(*CUMPLIMIENTO)
def empresa_editar(request, pk=None):
    from .forms import EmpresaForm
    from .models import Empresa
    empresa = get_object_or_404(Empresa, pk=pk) if pk else None
    form = EmpresaForm(request.POST or None, request.FILES or None, instance=empresa)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Empresa {form.instance.razon_social} guardada exitosamente.")
        return redirect("salas")
    return render(request, "core/form_simple.html", {
        "form": form, "titulo": "Editar empresa" if empresa else "Nueva empresa",
        "subtitulo": "Empresas titulares de salas de juego (Sujetos Obligados UIF)", "volver": "salas"})


# --- Listas de vigilancia (Título VI) --------------------------------------

@rol_requerido(*CUMPLIMIENTO)
def listas(request):
    form = ListaVigilanciaForm(prefix="uno")
    carga = CargaListaForm(prefix="csv")
    if request.method == "POST" and "uno-nombre" in request.POST:
        form = ListaVigilanciaForm(request.POST, prefix="uno")
        if form.is_valid():
            form.save()
            messages.success(request, "Registro agregado a la lista.")
            return redirect("listas")
    elif request.method == "POST":
        carga = CargaListaForm(request.POST, request.FILES, prefix="csv")
        if carga.is_valid():
            tipo = carga.cleaned_data["tipo_lista"]
            filas = carga.cleaned_data["filas"]
            with transaction.atomic():
                if carga.cleaned_data["reemplazar"]:
                    ListaVigilancia.objects.filter(tipo_lista=tipo).update(activo=False)
                ListaVigilancia.objects.bulk_create([
                    ListaVigilancia(tipo_lista=tipo, nombre=f["nombre"][:200],
                                    numero_documento=f.get("numero_documento", "")[:30],
                                    nacionalidad=f.get("nacionalidad", "")[:60],
                                    referencia=f.get("referencia", "")[:120]) for f in filas])
            messages.success(request, f"{len(filas)} registros cargados. Ejecute el cruce semanal "
                                      f"(python manage.py cruzar_listas) para revisar la base existente.")
            return redirect("listas")
    q = request.GET.get("q", "").strip()
    registros = ListaVigilancia.objects.filter(activo=True)
    if q:
        registros = registros.filter(Q(nombre__icontains=q) | Q(numero_documento__icontains=q))
    resumen = ListaVigilancia.objects.filter(activo=True).values("tipo_lista").annotate(n=Count("id"))
    return render(request, "core/listas.html", {
        "form": form, "carga": carga, "registros": registros[:100], "resumen": resumen, "q": q})


@require_POST
@rol_requerido(*CUMPLIMIENTO)
def ejecutar_cruce_web(request):
    """Art. 29.4: Cruce bajo demanda de la base contra listas vinculantes y restrictivas."""
    from .models import ejecutar_cruce_listas_total
    n_cli, n_per = ejecutar_cruce_listas_total()
    if n_cli > 0 or n_per > 0:
        messages.warning(
            request,
            f"Cruce periódico (Art. 29.4) completado: se detectaron {n_cli} alertas nuevas en clientes "
            f"y {n_per} coincidencias en colaboradores. Revise la bandeja de Alertas."
        )
    else:
        messages.success(
            request,
            "Cruce periódico (Art. 29.4) completado: 0 coincidencias detectadas. Toda la base de datos se encuentra conforme."
        )
    return redirect("listas")


# --- Gestión de Usuarios y Accesos -----------------------------------------

@rol_requerido(*CUMPLIMIENTO)
def usuarios_lista(request):
    """Listado y administración de cuentas de usuario del sistema."""
    from .models import Sala, Usuario
    qs = Usuario.objects.select_related("sala", "sala__empresa").order_by("username")
    q = request.GET.get("q", "").strip()
    rol = request.GET.get("rol", "").strip()
    sala_id = request.GET.get("sala", "").strip()

    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) |
                       Q(codigo_interno__icontains=q))
    if rol:
        qs = qs.filter(rol=rol)
    if sala_id:
        qs = qs.filter(sala_id=sala_id)

    salas = Sala.objects.filter(activa=True).select_related("empresa")
    return render(request, "core/usuarios_lista.html", {
        "usuarios": qs,
        "salas": salas,
        "q": q,
        "rol_actual": rol,
        "sala_actual": sala_id,
        "roles": Rol.choices,
    })


@rol_requerido(*CUMPLIMIENTO)
def usuario_crear(request):
    """Crea una nueva cuenta de usuario (Cajero, Supervisor, etc.) con contraseña y PIN."""
    from .forms import UsuarioForm
    form = UsuarioForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        u = form.save()
        messages.success(request, f"Usuario '{u.username}' ({u.get_rol_display()}) creado exitosamente.")
        return redirect("usuarios")
    return render(request, "core/form_simple.html", {
        "form": form,
        "titulo": "Nuevo Usuario del Sistema",
        "subtitulo": "Crear cuenta de acceso para cajero, supervisor o administrador",
        "volver": "usuarios",
    })


@rol_requerido(*CUMPLIMIENTO)
def usuario_editar(request, pk):
    """Modifica rol, sala, estado, contraseña o PIN de un usuario."""
    from .forms import UsuarioEditarForm
    from .models import Usuario
    u = get_object_or_404(Usuario, pk=pk)
    form = UsuarioEditarForm(request.POST or None, instance=u)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Usuario '{u.username}' actualizado correctamente.")
        return redirect("usuarios")
    return render(request, "core/form_simple.html", {
        "form": form,
        "titulo": f"Editar Usuario: {u.username}",
        "subtitulo": f"{u.get_full_name()} · Rol: {u.get_rol_display()}",
        "volver": "usuarios",
    })


@rol_requerido(*CUMPLIMIENTO)
def usuario_toggle(request, pk):
    """Activa o desactiva la cuenta de un usuario."""
    from .models import Usuario
    u = get_object_or_404(Usuario, pk=pk)
    if u.pk == request.user.pk:
        messages.error(request, "No puede desactivar su propia cuenta.")
        return redirect("usuarios")
    u.is_active = not u.is_active
    u.save(update_fields=["is_active"])
    estado = "activada" if u.is_active else "desactivada"
    messages.info(request, f"La cuenta de '{u.username}' ha sido {estado}.")
    return redirect("usuarios")


# --- Configuración del Sistema (SMTP / Alertas) ----------------------------

@rol_requerido(*CUMPLIMIENTO)
def bitacora_accesos(request):
    from .models import BitacoraAcceso
    qs = BitacoraAcceso.objects.select_related("usuario").order_by("-fecha")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(ruta__icontains=q) | Q(usuario__username__icontains=q) | Q(ip__icontains=q))
    pagina = Paginator(qs, 50).get_page(request.GET.get("page"))
    return render(request, "core/bitacora.html", {"pagina": pagina, "q": q})


@rol_requerido(*CUMPLIMIENTO)
def configuracion_sistema(request):
    """Configuración de servidor SMTP y notificaciones por correo."""
    from .forms import ConfiguracionSistemaForm
    from .models import ConfiguracionSistema, enviar_notificacion_email
    config = ConfiguracionSistema.get_solo()
    form = ConfiguracionSistemaForm(request.POST or None, instance=config)

    if request.method == "POST":
        accion = request.POST.get("accion")
        if accion == "probar_email":
            correo_prueba = request.POST.get("correo_prueba", "").strip() or request.user.email
            if not correo_prueba:
                messages.error(request, "Indique un correo de destino para la prueba.")
            else:
                exito = enviar_notificacion_email(
                    asunto="Prueba de conexión SMTP",
                    cuerpo=f"Este es un mensaje de prueba del Sistema PLAFT.\nFecha y hora del servidor: {timezone.now():%d/%m/%Y %H:%M:%S}",
                    destinatarios=[correo_prueba],
                )
                if exito:
                    messages.success(request, f"¡Correo de prueba enviado con éxito a {correo_prueba}!")
                else:
                    messages.error(request, "Fallo al enviar correo. Verifique servidor SMTP, puerto, usuario y contraseña.")
        elif form.is_valid():
            form.save()
            messages.success(request, "Configuración del sistema guardada correctamente.")
            return redirect("configuracion")

    return render(request, "core/configuracion.html", {
        "form": form,
        "config": config,
    })
