from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core import formatos
from core.models import Rol
from core.permisos import PERSONAL, rol_requerido, servir_archivo
from core.views import respuesta_docx

from .forms import (ColaboradorForm, DeclaracionPersonalForm, EstudiosFormSet, ExperienciasFormSet,
                    CapacitacionForm)
from .models import Colaborador, DeclaracionPersonal, Capacitacion, AsistenciaCapacitacion


@rol_requerido(*PERSONAL, Rol.AUDITOR)
def lista(request):
    q = request.GET.get("q", "").strip()
    estado = request.GET.get("estado", "")
    hoy = timezone.localdate()
    qs = Colaborador.objects.select_related("sala").prefetch_related("declaraciones")
    if request.GET.get("cesados") != "1":
        qs = qs.filter(Q(fecha_cese__isnull=True) | Q(fecha_cese__gte=hoy))
    if q:
        qs = qs.filter(Q(apellidos__icontains=q) | Q(nombres__icontains=q) | Q(numero_documento__icontains=q))
    colaboradores = list(qs)
    if estado == "pendientes":
        colaboradores = [c for c in colaboradores if not c.al_dia]
    total = len(colaboradores)
    comprendidos = [c for c in colaboradores if c.comprendido]
    return render(request, "personal/lista.html", {
        "colaboradores": colaboradores, "q": q, "estado": estado, "total": total,
        "con_anexo_v": sum(1 for c in comprendidos if c.anexo_v_al_dia),
        "con_anexo_iv": sum(1 for c in comprendidos if c.anexo_iv_vigente),
        "n_comprendidos": len(comprendidos),
    })


@rol_requerido(*PERSONAL)
def editar(request, pk=None):
    colaborador = get_object_or_404(Colaborador, pk=pk) if pk else None
    form = ColaboradorForm(request.POST or None, instance=colaborador)
    base = colaborador or Colaborador()
    estudios = EstudiosFormSet(request.POST or None, instance=base, prefix="est")
    experiencias = ExperienciasFormSet(request.POST or None, instance=base, prefix="exp")
    if request.method == "POST" and form.is_valid() and estudios.is_valid() and experiencias.is_valid():
        with transaction.atomic():
            obj = form.save()
            for fs in (estudios, experiencias):
                fs.instance = obj
                fs.save()
        messages.success(request, "Datos guardados. Recuerde que los cambios se comunican en 15 días (Art. 25.4).")
        return redirect("colaborador_detalle", pk=obj.pk)
    return render(request, "personal/form.html", {
        "form": form, "estudios": estudios, "experiencias": experiencias, "colaborador": colaborador})


@rol_requerido(*PERSONAL, Rol.AUDITOR)
def detalle(request, pk):
    c = get_object_or_404(Colaborador.objects.select_related("sala"), pk=pk)
    return render(request, "personal/detalle.html", {
        "c": c, "declaraciones": c.declaraciones.select_related("subido_por"),
        "dj_form": DeclaracionPersonalForm(colaborador=c),
    })


@require_POST
@rol_requerido(*PERSONAL)
def subir_dj(request, pk):
    c = get_object_or_404(Colaborador, pk=pk)
    form = DeclaracionPersonalForm(request.POST, request.FILES, colaborador=c)
    if form.is_valid():
        dj = form.save(request.user)
        messages.success(request, f"{dj.get_tipo_display()} cargada.")
    else:
        for errores in form.errors.values():
            for e in errores:
                messages.error(request, e)
    return redirect("colaborador_detalle", pk=pk)


@rol_requerido(*PERSONAL, Rol.AUDITOR)
def descargar_dj(request, pk):
    dj = get_object_or_404(DeclaracionPersonal.objects.select_related("colaborador"), pk=pk)
    return servir_archivo(dj.archivo, f"{dj.tipo}_{dj.colaborador.numero_documento}_{dj.fecha_firma:%Y%m%d}")


def _datos(c: Colaborador) -> dict:
    return {
        "nombre_completo": c.nombre_completo,
        "documento": f"{c.get_tipo_documento_display()} {c.numero_documento}",
        "nacionalidad": c.nacionalidad,
        "estado_civil": c.get_estado_civil_display(), "conyuge": c.conyuge_nombre,
        "profesion": c.profesion, "cargo": c.cargo, "domicilio": c.domicilio, "telefono": c.telefono,
        "estudios": [[e.descripcion, e.institucion, e.anio] for e in c.estudios.all()],
        "experiencias": [[e.empleador, e.cargo, e.inicio, e.fin] for e in c.experiencias.all()],
        "antecedentes": c.antecedentes, "bienes": c.patrimonio_bienes, "deudas": c.patrimonio_deudas,
        "ingresos_externos": c.ingresos_externos, "es_pep": c.es_pep_o_familiar, "detalle_pep": c.detalle_pep,
        "conflictos": c.conflictos_interes,
        "certificados": None if c.puesto_sensible else "No aplica al puesto",
        "lugar": "", "fecha": "",
    }


@rol_requerido(*PERSONAL)
def anexo_iv_prellenado(request, pk):
    c = get_object_or_404(Colaborador.objects.select_related("sala", "sala__empresa"), pk=pk)
    empresa = c.sala.empresa.razon_social if c.sala and c.sala.empresa else settings.EMPRESA_NOMBRE
    return respuesta_docx(formatos.anexo_iv(empresa, _datos(c)),
                          f"Anexo_IV_{c.numero_documento}.docx")


@rol_requerido(*PERSONAL)
def anexo_v_prellenado(request, pk):
    c = get_object_or_404(Colaborador.objects.select_related("sala", "sala__empresa"), pk=pk)
    empresa = c.sala.empresa.razon_social if c.sala and c.sala.empresa else settings.EMPRESA_NOMBRE
    return respuesta_docx(formatos.anexo_v(empresa, settings.MANUAL_VERSION, _datos(c)),
                          f"Anexo_V_{c.numero_documento}.docx")


# --- Capacitaciones PLAFT (Art. 26) ---------------------------------------

@rol_requerido(*PERSONAL, Rol.AUDITOR)
def capacitaciones_lista(request):
    anio_actual = timezone.localdate().year
    try:
        anio = int(request.GET.get("anio", anio_actual))
    except (ValueError, TypeError):
        anio = anio_actual
    qs = Capacitacion.objects.select_related("empresa", "creado_por").filter(fecha__year=anio).prefetch_related("asistencias")
    total_anio = qs.count()
    meta_cumplida = total_anio >= 2  # Art. 26 exige mínimo 2 anuales
    anios_disponibles = list(Capacitacion.objects.dates("fecha", "year", order="DESC"))
    anios = [d.year for d in anios_disponibles]
    if anio_actual not in anios:
        anios.insert(0, anio_actual)
    return render(request, "personal/capacitaciones_lista.html", {
        "capacitaciones": qs,
        "anio": anio,
        "anios": anios,
        "total_anio": total_anio,
        "meta_cumplida": meta_cumplida,
    })


@rol_requerido(*PERSONAL)
def capacitacion_crear(request):
    form = CapacitacionForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            cap = form.save(commit=False)
            cap.creado_por = request.user
            cap.save()
            # Poblar automáticamente a todos los colaboradores activos y comprendidos
            colabs = Colaborador.objects.filter(comprendido=True).filter(
                Q(fecha_cese__isnull=True) | Q(fecha_cese__gte=cap.fecha)
            )
            if cap.empresa:
                colabs = colabs.filter(Q(sala__empresa=cap.empresa) | Q(sala__isnull=True))
            for c in colabs:
                AsistenciaCapacitacion.objects.get_or_create(capacitacion=cap, colaborador=c)
        messages.success(request, f"Capacitación «{cap.tema}» registrada. Se generó la nómina de colaboradores convocados.")
        return redirect("capacitacion_detalle", pk=cap.pk)
    return render(request, "core/form_simple.html", {
        "form": form,
        "titulo": "Nueva capacitación PLAFT",
        "subtitulo": "Art. 26 – Programa y registro de capacitación continua",
        "volver": "capacitaciones",
    })


@rol_requerido(*PERSONAL, Rol.AUDITOR)
def capacitacion_detalle(request, pk):
    cap = get_object_or_404(Capacitacion.objects.select_related("empresa", "creado_por"), pk=pk)
    asistencias = cap.asistencias.select_related("colaborador", "colaborador__sala").order_by("colaborador__apellidos", "colaborador__nombres")

    if request.method == "POST" and request.user.tiene_rol(*PERSONAL):
        with transaction.atomic():
            for a in asistencias:
                asistio_key = f"asistio_{a.pk}"
                nota_key = f"nota_{a.pk}"
                a.asistio = asistio_key in request.POST
                raw_nota = request.POST.get(nota_key, "").strip()
                if raw_nota.isdigit():
                    a.nota_evaluacion = min(20, max(0, int(raw_nota)))
                    a.aprobado = a.nota_evaluacion >= 11
                elif raw_nota == "":
                    a.nota_evaluacion = None
                    a.aprobado = a.asistio
                a.save(update_fields=["asistio", "nota_evaluacion", "aprobado"])
        messages.success(request, "Asistencias y evaluaciones registradas correctamente.")
        return redirect("capacitacion_detalle", pk=pk)

    return render(request, "personal/capacitacion_detalle.html", {
        "cap": cap,
        "asistencias": asistencias,
        "total_asistentes": cap.total_asistentes,
        "total_aprobados": cap.total_aprobados,
    })


@rol_requerido(*PERSONAL, Rol.AUDITOR)
def capacitacion_archivo(request, pk, campo):
    cap = get_object_or_404(Capacitacion, pk=pk)
    archivo = {"material": cap.material, "acta": cap.acta_firmada}.get(campo)
    return servir_archivo(archivo, f"{campo}_{cap.pk}")
