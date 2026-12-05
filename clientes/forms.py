from django import forms
from django.forms import inlineformset_factory
from django.utils import timezone

from core import reglas
from core.archivos import calcular_sha256
from core.forms import EstiloMixin, FechaInput

from .models import Cliente, CondicionPEP, DeclaracionCliente, FamiliarPEP, TipoDJCliente


class ClienteForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = Cliente
        fields = [
            "tipo_documento", "numero_documento", "apellido_paterno", "apellido_materno", "nombres",
            "fecha_nacimiento", "nacionalidad", "es_residente", "pais_residencia", "estado_civil",
            "conyuge_nombre", "domicilio", "distrito", "provincia", "departamento", "telefono", "correo",
            "ocupacion", "actividad_economica", "empleador", "ruc_empleador", "cargo", "antiguedad",
            "rango_ingreso", "proposito_relacion", "condicion_pep", "pep_cargo", "pep_institucion",
            "pep_periodo", "pep_vinculado_nombre", "pep_parentesco", "foto", "documento_identidad_adjunto", "autoriza_datos",
        ]
        widgets = {"fecha_nacimiento": FechaInput()}

    def clean_fecha_nacimiento(self):
        fn = self.cleaned_data["fecha_nacimiento"]
        if not reglas.es_mayor_de_edad(fn, timezone.localdate()):
            raise forms.ValidationError("El cliente debe ser mayor de edad (Art. 18.3).")
        return fn

    def clean(self):
        d = super().clean()
        if d.get("estado_civil") in ("CASADO", "CONVIVIENTE") and not d.get("conyuge_nombre"):
            self.add_error("conyuge_nombre", "Obligatorio para casados o convivientes (Art. 18.1.e).")
        if d.get("es_residente") is False and not d.get("pais_residencia"):
            self.add_error("pais_residencia", "Indique el país de residencia del cliente no residente.")
        if d.get("condicion_pep") == CondicionPEP.PEP:
            for campo in ("pep_cargo", "pep_institucion", "pep_periodo"):
                if not d.get(campo):
                    self.add_error(campo, "Obligatorio para PEP (Art. 20.3).")
        if d.get("condicion_pep") == CondicionPEP.VINCULADO:
            for campo in ("pep_vinculado_nombre", "pep_parentesco"):
                if not d.get(campo):
                    self.add_error(campo, "Obligatorio para vinculados a PEP (Art. 18.1.k).")
        if d.get("nacionalidad", "").strip().upper() not in ("PERUANA", "PERÚ", "PERU") and \
                d.get("tipo_documento") == "DNI":
            self.add_error("tipo_documento", "Los extranjeros se identifican con CE, pasaporte u otro documento.")
        return d


class FactoresRiesgoForm(EstiloMixin, forms.ModelForm):
    """Sólo el OC marca factores de régimen reforzado y la opinión previa."""
    class Meta:
        model = Cliente
        fields = ["investigado", "vinculado_investigado", "pais_alto_riesgo", "riesgo_residual",
                  "reforzado_manual", "opinion_oc"]


FamiliarPEPFormSet = inlineformset_factory(
    Cliente, FamiliarPEP, fields=["nombre", "vinculo", "documento"], extra=2, can_delete=True,
    form=type("FamiliarPEPForm", (EstiloMixin, forms.ModelForm), {"Meta": type("Meta", (), {
        "model": FamiliarPEP, "fields": ["nombre", "vinculo", "documento"]})}),
)


class DeclaracionClienteForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = DeclaracionCliente
        fields = ["tipo", "fecha_firma", "archivo", "observaciones"]
        widgets = {"fecha_firma": FechaInput()}

    def __init__(self, *args, cliente=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.cliente = cliente
        if cliente is not None and not self.is_bound:
            self.initial.setdefault("tipo", TipoDJCliente.SBS_REFORZADO if cliente.es_reforzado
                                    else TipoDJCliente.SBS_GENERAL)
            self.initial.setdefault("fecha_firma", timezone.localdate())

    def clean_fecha_firma(self):
        f = self.cleaned_data["fecha_firma"]
        if f > timezone.localdate():
            raise forms.ValidationError("La fecha de firma no puede ser futura.")
        return f

    def clean(self):
        d = super().clean()
        if self.cliente and self.cliente.es_reforzado and d.get("tipo") == TipoDJCliente.SBS_GENERAL:
            self.add_error("tipo", "El cliente está en régimen reforzado: use el formato SBS de régimen reforzado.")
        return d

    def save(self, usuario, commit=True):
        dj = super().save(commit=False)
        dj.cliente = self.cliente
        dj.subido_por = usuario
        dj.nombre_original = self.cleaned_data["archivo"].name[:200]
        dj.sha256 = calcular_sha256(self.cleaned_data["archivo"])
        if commit:
            dj.save()
        return dj
