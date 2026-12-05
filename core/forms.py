import csv
import io

from django import forms

from . import reglas
from .models import (ConfiguracionSistema, Empresa, ListaVigilancia, ParametroMensual,
                    PlantillaFormato, Sala, TipoLista, Usuario)

INPUT = ("block w-full rounded-lg border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 shadow-sm "
         "focus:border-amber-500 focus:ring-amber-500")
CHECK = "h-4 w-4 rounded border-slate-300 text-amber-600 focus:ring-amber-500"
ARCHIVO = ("block w-full text-sm text-slate-600 file:mr-4 file:rounded-lg file:border-0 file:bg-slate-900 "
           "file:px-4 file:py-2 file:text-sm file:font-medium file:text-white hover:file:bg-slate-700")


class EstiloMixin:
    """Aplica las clases de Tailwind a todos los widgets."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            w = campo.widget
            if isinstance(w, forms.CheckboxInput):
                w.attrs.setdefault("class", CHECK)
            elif isinstance(w, forms.ClearableFileInput | forms.FileInput):
                w.attrs.setdefault("class", ARCHIVO)
                w.attrs.setdefault("accept", ".pdf,.jpg,.jpeg,.png")
            else:
                w.attrs.setdefault("class", INPUT)
            if isinstance(w, forms.Textarea) and str(w.attrs.get("rows", "10")) == "10":
                w.attrs["rows"] = 3


class FechaInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%d", **kwargs)


class FechaHoraInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%dT%H:%M", **kwargs)


class ParametroMensualForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = ParametroMensual
        fields = ["periodo", "tipo_cambio_promedio", "umbral_usd", "umbral_interno_pen",
                  "umbral_supervisor_pen", "fuente"]
        widgets = {"periodo": FechaInput()}
        help_texts = {"periodo": "Cualquier fecha del mes; se guarda como el día 1."}

    def clean_periodo(self):
        periodo = reglas.periodo_de(self.cleaned_data["periodo"])
        qs = ParametroMensual.objects.filter(periodo=periodo)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("Ya existe un parámetro para ese mes.")
        return periodo

    def clean(self):
        datos = super().clean()
        interno = datos.get("umbral_interno_pen")
        if interno and interno > reglas.UMBRAL_INTERNO_PEN:
            self.add_error("umbral_interno_pen", "El umbral interno sólo puede ajustarse a la baja (Art. 32.3).")
        return datos


class EmpresaForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = Empresa
        fields = ["razon_social", "nombre_comercial", "ruc", "codigo_uif", "correo", "direccion_fiscal", "logo", "activa"]


class SalaForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = Sala
        fields = ["empresa", "nombre", "correo", "telefono", "direccion", "distrito", "provincia", "departamento",
                  "tipo", "numero_maquinas", "numero_mesas", "resolucion_mincetur", "fecha_inicio", "nivel_riesgo",
                  "activa", "temporalmente_cerrada"]
        widgets = {"fecha_inicio": FechaInput()}


class PlantillaForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = PlantillaFormato
        fields = ["tipo", "nombre", "version", "archivo"]


class ListaVigilanciaForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = ListaVigilancia
        fields = ["tipo_lista", "nombre", "numero_documento", "nacionalidad", "referencia"]


class CargaListaForm(EstiloMixin, forms.Form):
    tipo_lista = forms.ChoiceField(choices=TipoLista.choices)
    archivo = forms.FileField(help_text="CSV con columnas: nombre, numero_documento, nacionalidad, referencia")
    reemplazar = forms.BooleanField(required=False, initial=True,
                                    help_text="Desactiva los registros anteriores de esta lista.")

    def clean_archivo(self):
        archivo = self.cleaned_data["archivo"]
        if not archivo.name.lower().endswith(".csv"):
            raise forms.ValidationError("Suba un archivo .csv")
        contenido = archivo.read().decode("utf-8-sig", errors="replace")
        lector = csv.DictReader(io.StringIO(contenido))
        if not lector.fieldnames or "nombre" not in [c.strip().lower() for c in lector.fieldnames]:
            raise forms.ValidationError("El CSV debe tener al menos la columna 'nombre'.")
        filas = []
        for fila in lector:
            fila = {(k or "").strip().lower(): (v or "").strip() for k, v in fila.items()}
            if fila.get("nombre"):
                filas.append(fila)
        self.cleaned_data["filas"] = filas
        return archivo


class UsuarioForm(EstiloMixin, forms.ModelForm):
    password = forms.CharField(label="Contraseña inicial", widget=forms.PasswordInput(), required=True)
    pin = forms.CharField(label="PIN de supervisor (4 a 6 dígitos)", max_length=6, required=False,
                          help_text="Opcional. Clave numérica rápida para autorizar operaciones en caja.",
                          widget=forms.PasswordInput(attrs={"placeholder": "Ej. 1234"}))

    class Meta:
        model = Usuario
        fields = ["username", "first_name", "last_name", "email", "rol", "sala", "codigo_interno", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sala"].queryset = Sala.objects.select_related("empresa").filter(activa=True)
        self.fields["sala"].empty_label = "Sin sala asignada (Oficiales / Admin global)"

    def clean_pin(self):
        pin = self.cleaned_data.get("pin", "").strip()
        if pin and not pin.isdigit():
            raise forms.ValidationError("El PIN debe contener únicamente dígitos numéricos.")
        return pin

    def save(self, commit=True):
        u = super().save(commit=False)
        u.set_password(self.cleaned_data["password"])
        pin = self.cleaned_data.get("pin")
        if pin:
            u.set_pin(pin)
        if commit:
            u.save()
        return u


class UsuarioEditarForm(EstiloMixin, forms.ModelForm):
    nueva_password = forms.CharField(label="Cambiar contraseña", widget=forms.PasswordInput(), required=False,
                                     help_text="Deje en blanco si no desea modificar la contraseña actual.")
    pin = forms.CharField(label="PIN de supervisor (4 a 6 dígitos)", max_length=6, required=False,
                          help_text="Clave numérica para autorizaciones rápidas en caja.",
                          widget=forms.PasswordInput(attrs={"placeholder": "Deje en blanco para no cambiar"}))

    class Meta:
        model = Usuario
        fields = ["username", "first_name", "last_name", "email", "rol", "sala", "codigo_interno", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sala"].queryset = Sala.objects.select_related("empresa").filter(activa=True)
        self.fields["sala"].empty_label = "Sin sala asignada (Oficiales / Admin global)"

    def clean_pin(self):
        pin = self.cleaned_data.get("pin", "").strip()
        if pin and not pin.isdigit():
            raise forms.ValidationError("El PIN debe contener únicamente dígitos numéricos.")
        return pin

    def save(self, commit=True):
        u = super().save(commit=False)
        p = self.cleaned_data.get("nueva_password")
        if p:
            u.set_password(p)
        pin = self.cleaned_data.get("pin")
        if pin:
            u.set_pin(pin)
        if commit:
            u.save()
        return u


class ConfiguracionSistemaForm(EstiloMixin, forms.ModelForm):
    smtp_password = forms.CharField(
        label="Contraseña SMTP",
        widget=forms.PasswordInput(render_value=False),
        required=False,
        help_text="Deje en blanco para mantener la contraseña actual.",
    )

    class Meta:
        model = ConfiguracionSistema
        fields = [
            "smtp_activo", "smtp_host", "smtp_port", "smtp_usuario", "smtp_password",
            "smtp_use_tls", "smtp_use_ssl", "correo_oficial",
            "notificar_coincidencia_listas", "notificar_operacion_retenida", "notificar_inusuales",
        ]

    def save(self, commit=True):
        obj = super().save(commit=False)
        raw = self.cleaned_data.get("smtp_password", "").strip()
        if raw:
            obj.set_smtp_password(raw)
        elif not raw and self.instance.pk:
            # Mantener la contraseña cifrada existente
            obj.smtp_password = ConfiguracionSistema.objects.get(pk=self.instance.pk).smtp_password
        if commit:
            obj.save()
        return obj
