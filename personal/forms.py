from django import forms
from django.conf import settings
from django.forms import inlineformset_factory
from django.utils import timezone

from core.archivos import calcular_sha256
from core.forms import EstiloMixin, FechaInput

from .models import (Colaborador, DeclaracionPersonal, EstudioColaborador, ExperienciaColaborador,
                     TipoDJPersonal, Capacitacion)


class ColaboradorForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = Colaborador
        fields = [
            "tipo", "comprendido", "tipo_documento", "numero_documento", "apellidos", "nombres", "nacionalidad",
            "estado_civil", "conyuge_nombre", "profesion", "cargo", "area", "sala", "domicilio", "telefono",
            "correo", "fecha_ingreso", "fecha_cese", "puesto_sensible", "antecedentes", "patrimonio_bienes",
            "patrimonio_deudas", "ingresos_externos", "es_pep_o_familiar", "detalle_pep", "conflictos_interes",
            "usuario",
        ]
        widgets = {"fecha_ingreso": FechaInput(), "fecha_cese": FechaInput()}

    def clean(self):
        d = super().clean()
        if d.get("estado_civil") in ("CASADO", "CONVIVIENTE") and not d.get("conyuge_nombre"):
            self.add_error("conyuge_nombre", "Obligatorio para casados o convivientes (Art. 25.2.c).")
        if d.get("es_pep_o_familiar") and not d.get("detalle_pep"):
            self.add_error("detalle_pep", "Detalle la condición PEP.")
        return d


def _form(modelo, campos):
    meta = type("Meta", (), {"model": modelo, "fields": campos})
    return type(f"{modelo.__name__}Form", (EstiloMixin, forms.ModelForm), {"Meta": meta})


EstudiosFormSet = inlineformset_factory(
    Colaborador, EstudioColaborador, form=_form(EstudioColaborador, ["descripcion", "institucion", "anio"]),
    extra=2, can_delete=True)
ExperienciasFormSet = inlineformset_factory(
    Colaborador, ExperienciaColaborador,
    form=_form(ExperienciaColaborador, ["empleador", "cargo", "inicio", "fin"]), extra=2, can_delete=True)


class DeclaracionPersonalForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = DeclaracionPersonal
        fields = ["tipo", "fecha_firma", "version_manual", "archivo", "observaciones"]
        widgets = {"fecha_firma": FechaInput()}

    def __init__(self, *args, colaborador=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.colaborador = colaborador
        if not self.is_bound:
            self.initial.setdefault("fecha_firma", timezone.localdate())
            self.initial.setdefault("version_manual", settings.MANUAL_VERSION)

    def clean_fecha_firma(self):
        f = self.cleaned_data["fecha_firma"]
        if f > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return f

    def clean(self):
        d = super().clean()
        if d.get("tipo") != TipoDJPersonal.ANEXO_V:
            d["version_manual"] = ""
        return d

    def save(self, usuario, commit=True):
        dj = super().save(commit=False)
        dj.colaborador = self.colaborador
        dj.subido_por = usuario
        dj.nombre_original = self.cleaned_data["archivo"].name[:200]
        dj.sha256 = calcular_sha256(self.cleaned_data["archivo"])
        if commit:
            dj.save()
        return dj


class CapacitacionForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = Capacitacion
        fields = [
            "tema", "fecha", "horas_lectivas", "modalidad", "expositor", "cargo_expositor",
            "empresa", "objetivo", "material", "acta_firmada"
        ]
        widgets = {
            "fecha": FechaInput(),
            "objetivo": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial.setdefault("fecha", timezone.localdate())
