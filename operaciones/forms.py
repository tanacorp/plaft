from datetime import timedelta

from django import forms
from django.utils import timezone

from core.forms import EstiloMixin, FechaHoraInput, FechaInput
from core.models import Empresa, Sala

from .models import (MEDIOS_CON_CUENTA, ConclusionInusual, Modalidad, Operacion, OperacionInusual,
                     OrigenFondos, TipoBeneficiario, TipoOperacion)


class OperacionForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = Operacion
        fields = [
            "tipo", "modalidad", "fecha_hora", "sala", "lugar", "monto", "moneda", "medio_pago",
            "entidad_financiera", "numero_cuenta", "origen_fondos", "origen_fondos_detalle",
            "tipo_promocion", "nombre_promocion", "descripcion_premio", "premio_en_especie", "acta_entrega",
            "a_favor_propio", "beneficiario_tipo", "beneficiario_nombre", "beneficiario_documento",
            "beneficiario_es_pep", "beneficiario_final", "autorizacion_tercero", "contingencia", "observacion",
        ]
        widgets = {"fecha_hora": FechaHoraInput(), "observacion": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        self.fields["sala"].queryset = Sala.objects.filter(activa=True)
        if not self.is_bound:
            self.initial.setdefault("fecha_hora", timezone.localtime().replace(second=0, microsecond=0))
            if usuario and usuario.sala_id:
                self.initial.setdefault("sala", usuario.sala_id)
        if usuario and usuario.rol in ("CAJERO", "SUPERVISOR") and usuario.sala_id:
            self.fields["sala"].queryset = Sala.objects.filter(pk=usuario.sala_id)
        self.fields["monto"].widget.attrs.update({"step": "0.01", "min": "0.01", "inputmode": "decimal"})
        # Se completan en clean() según el tipo de operación
        self.fields["modalidad"].required = False
        self.fields["origen_fondos"].required = False

    def clean_fecha_hora(self):
        fh = self.cleaned_data["fecha_hora"]
        ahora = timezone.now()
        if fh > ahora + timedelta(minutes=5):
            raise forms.ValidationError("La fecha y hora no puede ser futura.")
        return fh

    def clean(self):
        d = super().clean()
        tipo = d.get("tipo")
        fh = d.get("fecha_hora")
        es_oc = bool(self.usuario and self.usuario.es_oficial)
        if fh and not es_oc:
            if d.get("contingencia"):
                if timezone.now() - fh > timedelta(hours=24):
                    self.add_error("fecha_hora", "El formato de contingencia se digitaliza dentro de 24 horas "
                                                 "(Art. 32.5). Comunique al OC.")
            elif timezone.localtime(fh).date() != timezone.localdate():
                self.add_error("fecha_hora", "Las operaciones se registran el mismo día en que ocurren (Art. 32.5).")

        if tipo == TipoOperacion.PREMIO:
            d["modalidad"] = Modalidad.PREMIO
            d["origen_fondos"] = d.get("origen_fondos") or OrigenFondos.PREMIO
            for campo in ("tipo_promocion", "descripcion_premio"):
                if not d.get(campo):
                    self.add_error(campo, "Obligatorio para premios (Art. 32.4).")
        elif tipo == TipoOperacion.CANJE:
            if not d.get("modalidad") or d.get("modalidad") == Modalidad.PREMIO:
                self.add_error("modalidad", "Seleccione la modalidad del canje.")
            if not d.get("origen_fondos"):
                self.add_error("origen_fondos", "Indique el origen de los fondos (Art. 21.2).")

        if d.get("medio_pago") in MEDIOS_CON_CUENTA and not d.get("numero_cuenta"):
            self.add_error("numero_cuenta", "Indique la cuenta del sistema financiero a nombre del cliente.")
        if d.get("origen_fondos") == OrigenFondos.OTRO and not d.get("origen_fondos_detalle"):
            self.add_error("origen_fondos_detalle", "Especifique el origen de los fondos.")

        if d.get("a_favor_propio") is False:
            for campo in ("beneficiario_tipo", "beneficiario_nombre", "beneficiario_documento"):
                if not d.get(campo):
                    self.add_error(campo, "Obligatorio cuando la operación es a favor de un tercero (Art. 21.2).")
            if d.get("beneficiario_tipo") == TipoBeneficiario.PJ and not d.get("beneficiario_final"):
                self.add_error("beneficiario_final", "Identifique al beneficiario final (D. Leg. 1372).")
        return d


class FiltroOperacionesForm(EstiloMixin, forms.Form):
    desde = forms.DateField(required=False, widget=FechaInput())
    hasta = forms.DateField(required=False, widget=FechaInput())
    empresa = forms.ModelChoiceField(queryset=Empresa.objects.filter(activa=True), required=False, empty_label="Todas las empresas")
    sala = forms.ModelChoiceField(queryset=Sala.objects.all(), required=False, empty_label="Todas las salas")
    tipo = forms.ChoiceField(choices=[("", "Todos los tipos")] + list(TipoOperacion.choices), required=False)
    estado = forms.ChoiceField(choices=[("", "Todos los estados")] + list(Operacion._meta.get_field("estado").choices),
                               required=False)
    solo_normativo = forms.BooleanField(required=False, label="Sólo umbral normativo (UIF)")
    q = forms.CharField(required=False, label="Cliente / documento / correlativo")


class AccionForm(forms.Form):
    texto = forms.CharField(widget=forms.Textarea, required=False)


class InusualForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = OperacionInusual
        fields = [
            "fecha_hora_deteccion", "sala", "detectado_por", "cargo_detector", "cliente", "cliente_no_identificado",
            "tipo_operacion", "monto", "moneda", "medio_pago", "forma_pago", "origen_fondos", "numero_comprobante",
            "condicion_participante", "descripcion_hechos", "senales_alerta", "fuente_senal", "realizada",
            "evidencia", "evidencia_descripcion",
        ]
        widgets = {"fecha_hora_deteccion": FechaHoraInput(), "cliente": forms.HiddenInput()}

    def clean(self):
        d = super().clean()
        if not d.get("cliente") and not d.get("cliente_no_identificado"):
            self.add_error("cliente_no_identificado", "Describa al cliente aunque no haya sido identificado.")
        return d


class CalificacionForm(EstiloMixin, forms.ModelForm):
    class Meta:
        model = OperacionInusual
        fields = ["analisis", "conclusion", "argumentos", "motivo_exceso_plazo", "numero_ros", "ros_enviado_en",
                  "constancia_ros", "acciones"]
        widgets = {"ros_enviado_en": FechaHoraInput()}

    def clean(self):
        d = super().clean()
        c = d.get("conclusion")
        if c in (ConclusionInusual.NO_SOSPECHOSA, ConclusionInusual.SOSPECHOSA):
            if not d.get("analisis") or not d.get("argumentos"):
                self.add_error("argumentos", "El sustento debe contener el análisis y los argumentos (Art. 39.2).")
            if self.instance.plazo_vencido and not d.get("motivo_exceso_plazo"):
                self.add_error("motivo_exceso_plazo", "Se excedió el plazo de 15 días: deje constancia del motivo "
                                                      "(Art. 40.2).")
        if d.get("ros_enviado_en") and c != ConclusionInusual.SOSPECHOSA:
            self.add_error("ros_enviado_en", "Sólo las operaciones sospechosas generan ROS.")
        if d.get("ros_enviado_en") and not d.get("numero_ros"):
            self.add_error("numero_ros", "Indique el número de ROS asignado en ROSEL.")
        return d
