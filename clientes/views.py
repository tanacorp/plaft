from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core import formatos
from core.models import Rol
from core.permisos import CAJA, rol_requerido, servir_archivo
from core.views import respuesta_docx

from .forms import ClienteForm, DeclaracionClienteForm, FactoresRiesgoForm, FamiliarPEPFormSet
from .models import Cliente, DeclaracionCliente, Regimen


@rol_requerido(*CAJA, Rol.AUDITOR)
def lista(request):
    q = request.GET.get("q", "").strip()
    regimen = request.GET.get("regimen", "")
    qs = Cliente.objects.all().prefetch_related("declaraciones")
    if q:
        qs = qs.filter(Q(numero_documento__icontains=q) | Q(apellido_paterno__icontains=q) |
                       Q(apellido_materno__icontains=q) | Q(nombres__icontains=q))
    if regimen in Regimen.values:
        qs = qs.filter(regimen=regimen)
    pagina = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "clientes/lista.html", {"pagina": pagina, "q": q, "regimen": regimen})


@rol_requerido(*CAJA)
def editar(request, pk=None):
    cliente = get_object_or_404(Cliente, pk=pk) if pk else None
    inicial = {}
    if not cliente:
        inicial = {"numero_documento": request.GET.get("doc", ""), "tipo_documento": request.GET.get("tipo", "DNI")}
    form = ClienteForm(request.POST or None, request.FILES or None, instance=cliente, initial=inicial)
    formset = FamiliarPEPFormSet(request.POST or None, instance=cliente or Cliente(), prefix="fam")
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            obj = form.save(commit=False)
            if not obj.pk:
                obj.creado_por = request.user
            era_reforzado = cliente.es_reforzado if cliente else False
            obj.save()
            formset.instance = obj
            formset.save()
        if obj.es_reforzado and not era_reforzado:
            messages.warning(request, "El cliente quedó en RÉGIMEN REFORZADO (" + "; ".join(obj.motivos_reforzado())
                             + "). Requiere aprobación de Gerencia General y DJ de régimen reforzado.")
        else:
            messages.success(request, "Cliente guardado.")
        siguiente = request.GET.get("next")
        if siguiente and siguiente.startswith("/"):
            return redirect(f"{siguiente}?cliente={obj.pk}" if "?" not in siguiente else siguiente)
        return redirect("cliente_detalle", pk=obj.pk)
    return render(request, "clientes/form.html", {"form": form, "formset": formset, "cliente": cliente})


@rol_requerido(*CAJA, Rol.AUDITOR)
def detalle(request, pk):
    cliente = get_object_or_404(Cliente.objects.prefetch_related("familiares_pep"), pk=pk)
    ctx = {
        "c": cliente,
        "declaraciones": cliente.declaraciones.select_related("subido_por"),
        "operaciones": cliente.operaciones.select_related("sala")[:20],
        "dj_form": DeclaracionClienteForm(cliente=cliente),
        "riesgo_form": FactoresRiesgoForm(instance=cliente) if request.user.es_oficial else None,
        "alertas": cliente.alertas.all()[:10] if request.user.es_oficial else None,
        "puede_aprobar": request.user.tiene_rol(Rol.GERENCIA),
    }
    return render(request, "clientes/detalle.html", ctx)


@require_POST
@rol_requerido(*CAJA)
def subir_dj(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    form = DeclaracionClienteForm(request.POST, request.FILES, cliente=cliente)
    if form.is_valid():
        dj = form.save(request.user)
        messages.success(request, f"Declaración cargada. Vigente hasta el {dj.vigente_hasta:%d/%m/%Y}.")
    else:
        for campo, errores in form.errors.items():
            for e in errores:
                messages.error(request, f"{form.fields[campo].label if campo in form.fields else ''} {e}".strip())
    return redirect("cliente_detalle", pk=pk)


@rol_requerido(*CAJA, Rol.AUDITOR)
def descargar_dj(request, pk):
    dj = get_object_or_404(DeclaracionCliente.objects.select_related("cliente"), pk=pk)
    nombre = f"{dj.tipo}_{dj.cliente.numero_documento}_{dj.fecha_firma:%Y%m%d}"
    return servir_archivo(dj.archivo, nombre)


@require_POST
@rol_requerido(Rol.OFICIAL)
def anular_dj(request, pk):
    dj = get_object_or_404(DeclaracionCliente, pk=pk)
    motivo = request.POST.get("motivo", "").strip()
    if not motivo:
        messages.error(request, "Indique el motivo de la anulación.")
    else:
        dj.anulada = True
        dj.motivo_anulacion = motivo[:200]
        dj.save(update_fields=["anulada", "motivo_anulacion"])
        messages.success(request, "Declaración anulada. El archivo se conserva (Art. 35).")
    return redirect("cliente_detalle", pk=dj.cliente_id)


def datos_anexo_iii(cliente: Cliente, usuario=None) -> dict:
    hoy = timezone.localdate()
    pep = {"NO": "No soy PEP ni tengo vínculo con PEP", "PEP": "Soy PEP",
           "VINCULADO": "Familiar o asociado de PEP"}[cliente.condicion_pep]
    return {
        "ficha": f"CL-{cliente.pk:06d}",
        "fecha_llenado": "",
        "nombre_completo": cliente.nombre_completo,
        "documento": f"{cliente.get_tipo_documento_display()} {cliente.numero_documento}",
        "nacionalidad": cliente.nacionalidad,
        "nacimiento_edad": f"{cliente.fecha_nacimiento:%d/%m/%Y} / {cliente.edad(hoy)} años",
        "estado_civil": cliente.get_estado_civil_display(),
        "conyuge": cliente.conyuge_nombre,
        "residente": "Sí" if cliente.es_residente else "No",
        "pais_residencia": cliente.pais_residencia,
        "domicilio": cliente.domicilio,
        "ubigeo": " / ".join(x for x in [cliente.distrito, cliente.provincia, cliente.departamento] if x),
        "telefono": cliente.telefono, "correo": cliente.correo,
        "actividad": cliente.actividad_economica, "empleador": cliente.empleador, "ruc": cliente.ruc_empleador,
        "cargo": cliente.cargo or cliente.ocupacion, "antiguedad": cliente.antiguedad,
        "proposito": cliente.proposito_relacion,
        "rango_ingreso": cliente.get_rango_ingreso_display() if cliente.rango_ingreso else None,
        "pep": pep,
        "pep_cargo": " – ".join(x for x in [cliente.pep_cargo, cliente.pep_institucion] if x),
        "pep_periodo": cliente.pep_periodo,
        "pep_vinculo": " – ".join(x for x in [cliente.pep_vinculado_nombre, cliente.pep_parentesco] if x),
        "regimen": "Reforzado" if cliente.es_reforzado else "General",
        "motivos_regimen": "; ".join(cliente.motivos_reforzado()),
        "cajero": f"{usuario.get_full_name() or usuario.username} ({usuario.codigo_interno})" if usuario else "",
    }


@login_required
def anexo_iii_prellenado(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    empresa = request.user.sala.empresa.razon_social if request.user.sala and request.user.sala.empresa else settings.EMPRESA_NOMBRE
    contenido = formatos.anexo_iii(empresa, datos_anexo_iii(cliente, request.user))
    return respuesta_docx(contenido, f"Anexo_III_{cliente.numero_documento}.docx")


@require_POST
@rol_requerido(Rol.OFICIAL)
def factores_riesgo(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    form = FactoresRiesgoForm(request.POST, instance=cliente)
    if form.is_valid():
        form.save()
        messages.success(request, f"Factores actualizados. Régimen: {cliente.get_regimen_display()}.")
    return redirect("cliente_detalle", pk=pk)


@require_POST
@rol_requerido(Rol.GERENCIA)
def aprobar_reforzado(request, pk):
    """Art. 19.3: la aceptación y mantenimiento de la relación corresponden a la Gerencia General."""
    cliente = get_object_or_404(Cliente, pk=pk)
    if not cliente.es_reforzado:
        messages.info(request, "El cliente está en régimen general.")
    elif request.POST.get("decision") == "aprobar":
        cliente.aprobado_por = request.user
        cliente.aprobado_en = timezone.now()
        cliente.save(update_fields=["aprobado_por", "aprobado_en"])
        messages.success(request, "Relación en régimen reforzado aprobada.")
    else:
        cliente.bloqueado = True
        cliente.motivo_bloqueo = "Relación no aceptada por Gerencia General (Art. 19.3)"
        cliente.save(update_fields=["bloqueado", "motivo_bloqueo"])
        messages.warning(request, "Relación no aceptada: el cliente queda bloqueado para nuevas operaciones.")
    return redirect("cliente_detalle", pk=pk)


@rol_requerido(*CAJA, Rol.AUDITOR)
def descargar_documento_identidad(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    return servir_archivo(cliente.documento_identidad_adjunto, f"DocIdentidad_{cliente.numero_documento}")


@rol_requerido(*CAJA, Rol.AUDITOR)
def descargar_foto(request, pk):
    cliente = get_object_or_404(Cliente, pk=pk)
    return servir_archivo(cliente.foto, f"Foto_{cliente.numero_documento}")
