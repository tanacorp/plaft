import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from core import reglas
from core.archivos import ruta_dj_cliente, validar_archivo
from core.models import NivelRiesgo


class TipoDocumento(models.TextChoices):
    DNI = "DNI", "DNI"
    CE = "CE", "Carné de extranjería"
    PAS = "PAS", "Pasaporte"
    PTP = "PTP", "PTP / CPP"
    OTRO = "OTRO", "Otro documento legal"


class EstadoCivil(models.TextChoices):
    SOLTERO = "SOLTERO", "Soltero(a)"
    CASADO = "CASADO", "Casado(a)"
    CONVIVIENTE = "CONVIVIENTE", "Conviviente"
    DIVORCIADO = "DIVORCIADO", "Divorciado(a)"
    VIUDO = "VIUDO", "Viudo(a)"


class RangoIngreso(models.TextChoices):
    """Anexo III, sección C."""
    R1 = "R1", "Hasta S/ 3,000"
    R2 = "R2", "S/ 3,001 – 6,000"
    R3 = "R3", "S/ 6,001 – 12,000"
    R4 = "R4", "S/ 12,001 – 25,000"
    R5 = "R5", "Más de S/ 25,000"


TOPE_RANGO_INGRESO = {"R1": 3000, "R2": 6000, "R3": 12000, "R4": 25000, "R5": None}


class CondicionPEP(models.TextChoices):
    NO = "NO", "No es PEP ni tiene vínculo con PEP"
    PEP = "PEP", "Es PEP"
    VINCULADO = "VINCULADO", "Pariente, cónyuge, conviviente o asociado de PEP"


class Regimen(models.TextChoices):
    GENERAL = "GENERAL", "Régimen general"
    REFORZADO = "REFORZADO", "Régimen reforzado"


class Cliente(models.Model):
    """Conocimiento del cliente – Art. 18 a 21 y Anexo III."""
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    sincronizado_en = models.DateTimeField(null=True, blank=True, editable=False,
                                           help_text="Última vez que este registro fue enviado al servidor central.")
    # Identificación
    tipo_documento = models.CharField(max_length=4, choices=TipoDocumento.choices, default=TipoDocumento.DNI)
    numero_documento = models.CharField("N° de documento", max_length=20)
    apellido_paterno = models.CharField(max_length=60)
    apellido_materno = models.CharField(max_length=60, blank=True)
    nombres = models.CharField(max_length=100)
    fecha_nacimiento = models.DateField("fecha de nacimiento")
    nacionalidad = models.CharField(max_length=60, default="PERUANA")
    es_residente = models.BooleanField("residente en el Perú", default=True)
    pais_residencia = models.CharField("país de residencia (no residentes)", max_length=60, blank=True)
    estado_civil = models.CharField(max_length=12, choices=EstadoCivil.choices)
    conyuge_nombre = models.CharField("nombres y apellidos del cónyuge o conviviente", max_length=160, blank=True)
    # Domicilio y contacto
    domicilio = models.CharField(max_length=200)
    distrito = models.CharField(max_length=80, blank=True)
    provincia = models.CharField(max_length=80, blank=True)
    departamento = models.CharField(max_length=80, blank=True)
    telefono = models.CharField("teléfono / celular", max_length=30)
    correo = models.EmailField("correo electrónico", blank=True)
    # Perfil económico
    ocupacion = models.CharField(max_length=100)
    actividad_economica = models.CharField(max_length=120, blank=True)
    empleador = models.CharField("empleador o negocio", max_length=150, blank=True)
    ruc_empleador = models.CharField("RUC", max_length=11, blank=True)
    cargo = models.CharField("cargo u ocupación", max_length=100, blank=True)
    antiguedad = models.CharField(max_length=40, blank=True)
    rango_ingreso = models.CharField("ingreso mensual aproximado", max_length=2,
                                     choices=RangoIngreso.choices, blank=True)
    proposito_relacion = models.CharField("propósito de la relación", max_length=200, blank=True,
                                          default="Juegos de casino y/o máquinas tragamonedas")
    # PEP (Art. 18.1 j-k, Art. 20)
    condicion_pep = models.CharField("condición PEP", max_length=10, choices=CondicionPEP.choices,
                                     default=CondicionPEP.NO)
    pep_cargo = models.CharField("cargo público", max_length=150, blank=True)
    pep_institucion = models.CharField("institución", max_length=150, blank=True)
    pep_periodo = models.CharField("periodo", max_length=60, blank=True)
    pep_vinculado_nombre = models.CharField("nombre del PEP vinculado", max_length=160, blank=True)
    pep_parentesco = models.CharField("parentesco o vínculo con el PEP", max_length=60, blank=True)
    # Factores de régimen reforzado (Art. 19.1)
    investigado = models.BooleanField("investigado por LA/FT o delitos precedentes", default=False)
    vinculado_investigado = models.BooleanField("vinculado a personas investigadas o procesadas", default=False)
    pais_alto_riesgo = models.BooleanField("vinculado a país de alto riesgo GAFI", default=False)
    riesgo_residual = models.CharField(max_length=10, choices=NivelRiesgo.choices, default=NivelRiesgo.BAJO)
    reforzado_manual = models.BooleanField(
        "marcar en régimen reforzado", default=False,
        help_text="Patrón no corresponde al perfil u otra decisión documentada del OC.")
    regimen = models.CharField(max_length=10, choices=Regimen.choices, default=Regimen.GENERAL, editable=False)
    # Aprobación del régimen reforzado (Art. 19.3)
    opinion_oc = models.TextField("opinión previa del OC (no vinculante)", blank=True)
    aprobado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name="clientes_aprobados")
    aprobado_en = models.DateTimeField(null=True, blank=True)
    # Datos personales y bloqueo
    autoriza_datos = models.BooleanField("autoriza tratamiento de datos (Ley 29733)", default=False)
    foto = models.FileField(
        "fotografía del cliente",
        upload_to="clientes/fotos/",
        validators=[validar_archivo],
        blank=True,
        null=True,
        help_text="Fotografía reciente o captura en ventanilla de caja.",
    )
    documento_identidad_adjunto = models.FileField(
        "copia del documento de identidad (DNI / CE / Pasaporte)",
        upload_to="clientes/documentos/",
        validators=[validar_archivo],
        blank=True,
        null=True,
        help_text="Copia escaneada o foto legible del documento de identidad oficial.",
    )
    bloqueado = models.BooleanField(default=False)
    motivo_bloqueo = models.CharField(max_length=200, blank=True)
    # Auditoría
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["apellido_paterno", "apellido_materno", "nombres"]
        constraints = [
            models.UniqueConstraint(fields=["tipo_documento", "numero_documento"], name="uq_cliente_documento"),
        ]
        indexes = [
            models.Index(fields=["numero_documento"]),
            models.Index(fields=["regimen"]),
        ]

    def __str__(self):
        return f"{self.nombre_completo} ({self.tipo_documento} {self.numero_documento})"

    # --- Propiedades de negocio ---
    @property
    def nombre_completo(self) -> str:
        return " ".join(p for p in [self.apellido_paterno, self.apellido_materno] if p) + f", {self.nombres}"

    @property
    def es_pep_o_vinculado(self) -> bool:
        return self.condicion_pep in (CondicionPEP.PEP, CondicionPEP.VINCULADO)

    def edad(self, a_la_fecha=None) -> int:
        return reglas.calcular_edad(self.fecha_nacimiento, a_la_fecha or timezone.localdate())

    def motivos_reforzado(self) -> list[str]:
        """Art. 19.1."""
        motivos = []
        if not self.es_residente:
            motivos.append("No residente")
        if self.condicion_pep == CondicionPEP.PEP:
            motivos.append("PEP")
        if self.condicion_pep == CondicionPEP.VINCULADO:
            motivos.append("Vinculado a PEP")
        if self.investigado:
            motivos.append("Investigado por LA/FT o delitos precedentes")
        if self.vinculado_investigado:
            motivos.append("Vinculado a investigados o procesados")
        if self.pais_alto_riesgo:
            motivos.append("Vinculado a país de alto riesgo GAFI")
        if self.riesgo_residual in (NivelRiesgo.ALTO, NivelRiesgo.MUY_ALTO):
            motivos.append(f"Riesgo residual {self.get_riesgo_residual_display().lower()}")
        if self.reforzado_manual:
            motivos.append("Marcado por el OC")
        return motivos

    @property
    def es_reforzado(self) -> bool:
        return self.regimen == Regimen.REFORZADO

    @property
    def reforzado_aprobado(self) -> bool:
        return bool(self.aprobado_por_id and self.aprobado_en)

    @property
    def ingreso_tope(self):
        return TOPE_RANGO_INGRESO.get(self.rango_ingreso)

    def declaracion_vigente(self):
        hoy = timezone.localdate()
        return (self.declaraciones.filter(anulada=False, vigente_hasta__gte=hoy,
                                          tipo__in=[TipoDJCliente.SBS_GENERAL, TipoDJCliente.SBS_REFORZADO])
                .order_by("-fecha_firma").first())

    @property
    def dj_vigente(self) -> bool:
        dj = self.declaracion_vigente()
        if not dj:
            return False
        # Si pasó a reforzado, la DJ de régimen general deja de ser suficiente.
        return not (self.es_reforzado and dj.regimen_al_firmar == Regimen.GENERAL)

    def save(self, *args, **kwargs):
        nuevo_regimen = Regimen.REFORZADO if self.motivos_reforzado() else Regimen.GENERAL
        if nuevo_regimen != self.regimen and nuevo_regimen == Regimen.REFORZADO:
            # Cambio a reforzado: la aprobación anterior (si la hubo) deja de valer.
            self.aprobado_por = None
            self.aprobado_en = None
        self.regimen = nuevo_regimen
        self.numero_documento = self.numero_documento.strip().upper()
        super().save(*args, **kwargs)


class FamiliarPEP(models.Model):
    """Art. 19.2.a: parientes hasta 2° grado, cónyuge o conviviente y sociedades del PEP."""
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name="familiares_pep")
    nombre = models.CharField("nombre o razón social", max_length=160)
    vinculo = models.CharField(max_length=60, help_text="Padre, hijo, hermano, cónyuge, socio, etc.")
    documento = models.CharField("documento / RUC", max_length=20, blank=True)

    class Meta:
        verbose_name = "familiar o vínculo PEP"
        verbose_name_plural = "familiares y vínculos PEP"

    def __str__(self):
        return f"{self.nombre} ({self.vinculo})"


class TipoDJCliente(models.TextChoices):
    SBS_GENERAL = "SBS_GENERAL", "DJ conocimiento del cliente – formato SBS régimen general"
    SBS_REFORZADO = "SBS_REFORZADO", "DJ conocimiento del cliente – formato SBS régimen reforzado"
    ANEXO_III = "ANEXO_III", "Anexo III – Información adicional del cliente"
    SUSTENTO_FONDOS = "SUSTENTO_FONDOS", "Sustento de origen de fondos"
    DOC_IDENTIDAD = "DOC_IDENTIDAD", "Copia del documento de identidad"


class DeclaracionCliente(models.Model):
    """Declaraciones juradas firmadas y escaneadas del cliente."""
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    sincronizado_en = models.DateTimeField(null=True, blank=True, editable=False)
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name="declaraciones")
    tipo = models.CharField("tipo de documento", max_length=16, choices=TipoDJCliente.choices)
    fecha_firma = models.DateField("fecha de firma")
    vigente_hasta = models.DateField(editable=False)
    regimen_al_firmar = models.CharField(max_length=10, choices=Regimen.choices, editable=False)
    archivo = models.FileField("archivo escaneado", upload_to=ruta_dj_cliente, validators=[validar_archivo])
    nombre_original = models.CharField(max_length=200, editable=False)
    sha256 = models.CharField(max_length=64, editable=False)
    observaciones = models.CharField(max_length=250, blank=True)
    anulada = models.BooleanField(default=False)
    motivo_anulacion = models.CharField(max_length=200, blank=True)
    subido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    subido_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_firma", "-subido_en"]
        verbose_name = "declaración jurada de cliente"
        verbose_name_plural = "declaraciones juradas de clientes"
        indexes = [models.Index(fields=["cliente", "tipo", "vigente_hasta"])]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.cliente} · {self.fecha_firma:%d/%m/%Y}"

    @property
    def vigente(self) -> bool:
        return not self.anulada and self.vigente_hasta >= timezone.localdate()

    def save(self, *args, **kwargs):
        if not self.regimen_al_firmar:
            self.regimen_al_firmar = self.cliente.regimen
        self.vigente_hasta = reglas.vigencia_dj_cliente(
            self.fecha_firma, reforzado=self.regimen_al_firmar == Regimen.REFORZADO)
        super().save(*args, **kwargs)
