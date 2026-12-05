from django.conf import settings
from django.db import models
from django.utils import timezone

from clientes.models import EstadoCivil, TipoDocumento
from core import reglas
from core.archivos import ruta_dj_personal, validar_archivo


class TipoColaborador(models.TextChoices):
    DIRECTOR = "DIRECTOR", "Director"
    ACCIONISTA = "ACCIONISTA", "Accionista con control"
    GERENTE = "GERENTE", "Gerente"
    OC = "OC", "Oficial de Cumplimiento / alterno"
    TRABAJADOR = "TRABAJADOR", "Trabajador"


class Colaborador(models.Model):
    """Directores, accionistas con control, gerentes y trabajadores – Art. 25."""
    tipo = models.CharField(max_length=10, choices=TipoColaborador.choices, default=TipoColaborador.TRABAJADOR)
    comprendido = models.BooleanField(
        "comprendido en el SPLAFT", default=True,
        help_text="Desmarcar sólo para labores no vinculadas a la explotación de juegos (Art. 1.3).")
    tipo_documento = models.CharField(max_length=4, choices=TipoDocumento.choices, default=TipoDocumento.DNI)
    numero_documento = models.CharField("N° de documento", max_length=20)
    apellidos = models.CharField(max_length=120)
    nombres = models.CharField(max_length=100)
    nacionalidad = models.CharField(max_length=60, default="PERUANA")
    estado_civil = models.CharField(max_length=12, choices=EstadoCivil.choices)
    conyuge_nombre = models.CharField("cónyuge o conviviente", max_length=160, blank=True)
    profesion = models.CharField("profesión u oficio", max_length=100)
    cargo = models.CharField("cargo en la Empresa", max_length=100)
    area = models.CharField(max_length=80, blank=True)
    sala = models.ForeignKey("core.Sala", on_delete=models.PROTECT, null=True, blank=True, related_name="colaboradores")
    domicilio = models.CharField(max_length=200)
    telefono = models.CharField(max_length=30)
    correo = models.EmailField(blank=True)
    fecha_ingreso = models.DateField()
    fecha_cese = models.DateField(null=True, blank=True)
    puesto_sensible = models.BooleanField(
        "caja, supervisión de sala, tesorería o promociones", default=False,
        help_text="Exige certificados de antecedentes policiales y penales (Art. 25.3).")
    antecedentes = models.TextField("antecedentes policiales y penales declarados", blank=True,
                                    help_text="Vacío = declara no registrar antecedentes.")
    patrimonio_bienes = models.TextField("bienes", blank=True)
    patrimonio_deudas = models.TextField("deudas", blank=True)
    ingresos_externos = models.TextField("ingresos fuera de la Empresa", blank=True)
    es_pep_o_familiar = models.BooleanField("PEP propio o de familiares", default=False)
    detalle_pep = models.TextField("detalle PEP (nombre, vínculo, cargo, entidad/periodo)", blank=True)
    conflictos_interes = models.TextField(blank=True)
    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="colaborador")
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["apellidos", "nombres"]
        verbose_name = "director o trabajador"
        verbose_name_plural = "directores y trabajadores"
        constraints = [
            models.UniqueConstraint(fields=["tipo_documento", "numero_documento"], name="uq_colaborador_documento"),
        ]

    def __str__(self):
        return f"{self.apellidos}, {self.nombres}"

    @property
    def nombre_completo(self):
        return f"{self.nombres} {self.apellidos}"

    @property
    def activo(self) -> bool:
        return self.fecha_cese is None or self.fecha_cese >= timezone.localdate()

    def ultima(self, tipo):
        return self.declaraciones.filter(tipo=tipo, anulada=False).order_by("-fecha_firma").first()

    @property
    def anexo_iv_vigente(self) -> bool:
        dj = self.ultima(TipoDJPersonal.ANEXO_IV)
        return bool(dj and dj.vigente_hasta and dj.vigente_hasta >= timezone.localdate())

    @property
    def anexo_v_al_dia(self) -> bool:
        return self.declaraciones.filter(tipo=TipoDJPersonal.ANEXO_V, anulada=False,
                                         version_manual=settings.MANUAL_VERSION).exists()

    @property
    def antecedentes_completos(self) -> bool:
        if not self.puesto_sensible:
            return True
        tipos = set(self.declaraciones.filter(anulada=False).values_list("tipo", flat=True))
        return {TipoDJPersonal.ANTECEDENTES_POLICIALES, TipoDJPersonal.ANTECEDENTES_PENALES} <= tipos

    @property
    def al_dia(self) -> bool:
        if not self.comprendido:
            return True
        return self.anexo_iv_vigente and self.anexo_v_al_dia and self.antecedentes_completos


class EstudioColaborador(models.Model):
    colaborador = models.ForeignKey(Colaborador, on_delete=models.CASCADE, related_name="estudios")
    descripcion = models.CharField("estudio / capacitación", max_length=150)
    institucion = models.CharField(max_length=150)
    anio = models.PositiveSmallIntegerField("año")

    class Meta:
        ordering = ["-anio"]


class ExperienciaColaborador(models.Model):
    """Experiencia laboral de los últimos 2 años previos a la contratación (Art. 25.2.i)."""
    colaborador = models.ForeignKey(Colaborador, on_delete=models.CASCADE, related_name="experiencias")
    empleador = models.CharField(max_length=150)
    cargo = models.CharField(max_length=100)
    inicio = models.CharField("inicio (mm/aaaa)", max_length=7)
    fin = models.CharField("fin (mm/aaaa)", max_length=7)


class TipoDJPersonal(models.TextChoices):
    ANEXO_IV = "ANEXO_IV", "Anexo IV – DJ de directores y trabajadores"
    ANEXO_V = "ANEXO_V", "Anexo V – DJ de recepción del Manual y del Código"
    ANTECEDENTES_POLICIALES = "ANT_POLICIALES", "Certificado de antecedentes policiales"
    ANTECEDENTES_PENALES = "ANT_PENALES", "Certificado de antecedentes penales"
    DOC_IDENTIDAD = "DOC_IDENTIDAD", "Copia del documento de identidad"
    CAMBIO_DATOS = "CAMBIO_DATOS", "Comunicación de cambio de información (15 días)"
    CAPACITACION = "CAPACITACION", "Constancia de capacitación"


class DeclaracionPersonal(models.Model):
    colaborador = models.ForeignKey(Colaborador, on_delete=models.PROTECT, related_name="declaraciones")
    tipo = models.CharField(max_length=16, choices=TipoDJPersonal.choices)
    fecha_firma = models.DateField("fecha de firma / emisión")
    vigente_hasta = models.DateField(null=True, blank=True, editable=False)
    version_manual = models.CharField(max_length=10, blank=True,
                                      help_text="Para el Anexo V: versión del Manual recibida.")
    archivo = models.FileField(upload_to=ruta_dj_personal, validators=[validar_archivo])
    nombre_original = models.CharField(max_length=200, editable=False)
    sha256 = models.CharField(max_length=64, editable=False)
    observaciones = models.CharField(max_length=250, blank=True)
    anulada = models.BooleanField(default=False)
    subido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    subido_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_firma"]
        verbose_name = "declaración / documento del personal"
        verbose_name_plural = "declaraciones y documentos del personal"

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.colaborador}"

    def save(self, *args, **kwargs):
        if self.tipo == TipoDJPersonal.ANEXO_IV:
            self.vigente_hasta = reglas.vigencia_dj_personal(self.fecha_firma)
        if self.tipo == TipoDJPersonal.ANEXO_V and not self.version_manual:
            self.version_manual = settings.MANUAL_VERSION
        super().save(*args, **kwargs)


class ModalidadCapacitacion(models.TextChoices):
    PRESENCIAL = "PRESENCIAL", "Presencial"
    VIRTUAL = "VIRTUAL", "Virtual (e-learning / videoconferencia)"
    MIXTA = "MIXTA", "Semipresencial / Mixta"


class Capacitacion(models.Model):
    """
    Art. 26: Capacitación y entrenamiento continuo en prevención del LA/FT.
    Mínimo 2 capacitaciones al año para directores, gerentes y trabajadores.
    """
    empresa = models.ForeignKey(
        "core.Empresa",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="capacitaciones",
        verbose_name="empresa titular",
        help_text="Dejar vacío si aplica a todas las salas y empresas del grupo.",
    )
    tema = models.CharField("tema / título del programa de capacitación", max_length=200)
    fecha = models.DateField("fecha de realización")
    horas_lectivas = models.PositiveSmallIntegerField("horas lectivas", default=2)
    modalidad = models.CharField(
        max_length=12,
        choices=ModalidadCapacitacion.choices,
        default=ModalidadCapacitacion.PRESENCIAL,
    )
    expositor = models.CharField("expositor / entidad capacitadora", max_length=150)
    cargo_expositor = models.CharField("cargo o especialidad del expositor", max_length=120, blank=True)
    objetivo = models.TextField("temario y objetivos de la capacitación", blank=True)
    material = models.FileField(
        "material didáctico / presentación",
        upload_to="capacitaciones/material/",
        validators=[validar_archivo],
        blank=True,
        null=True,
    )
    acta_firmada = models.FileField(
        "acta de asistencia firmada (escaneada)",
        upload_to="capacitaciones/actas/",
        validators=[validar_archivo],
        blank=True,
        null=True,
    )
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-fecha", "tema"]
        verbose_name = "capacitación PLAFT"
        verbose_name_plural = "capacitaciones PLAFT"

    def __str__(self):
        return f"{self.tema} ({self.fecha:%d/%m/%Y})"

    @property
    def total_asistentes(self) -> int:
        return self.asistencias.filter(asistio=True).count()

    @property
    def total_aprobados(self) -> int:
        return self.asistencias.filter(asistio=True, aprobado=True).count()


class AsistenciaCapacitacion(models.Model):
    """Registro individual de asistencia y evaluación a la capacitación (Art. 26)."""
    capacitacion = models.ForeignKey(Capacitacion, on_delete=models.CASCADE, related_name="asistencias")
    colaborador = models.ForeignKey(Colaborador, on_delete=models.CASCADE, related_name="asistencias_capacitacion")
    asistio = models.BooleanField("asistió", default=True)
    nota_evaluacion = models.PositiveSmallIntegerField(
        "nota de evaluación (0 a 20)",
        null=True,
        blank=True,
        help_text="Opcional. Calificación obtenida en la evaluación de conocimientos.",
    )
    aprobado = models.BooleanField("aprobó la evaluación", default=True)
    constancia = models.FileField(
        "certificado / constancia individual",
        upload_to="capacitaciones/constancias/",
        validators=[validar_archivo],
        blank=True,
        null=True,
    )
    observaciones = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["colaborador__apellidos", "colaborador__nombres"]
        verbose_name = "asistencia a capacitación"
        verbose_name_plural = "asistencias a capacitaciones"
        constraints = [
            models.UniqueConstraint(fields=["capacitacion", "colaborador"], name="uq_asistencia_colaborador"),
        ]

    def __str__(self):
        return f"{self.colaborador} - {self.capacitacion.tema}"
