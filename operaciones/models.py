from datetime import timedelta
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from clientes.models import CondicionPEP, Regimen
from core import reglas
from core.archivos import ruta_evidencia_inusual, ruta_sustento_operacion, validar_archivo


class TipoOperacion(models.TextChoices):
    CANJE = "CANJE", "Canje de fichas, tickets u otro medio de juego"
    PREMIO = "PREMIO", "Premio de promoción comercial"


class Modalidad(models.TextChoices):
    DINERO_A_FICHAS = "DINERO_FICHAS", "Dinero por fichas"
    FICHAS_A_DINERO = "FICHAS_DINERO", "Fichas por dinero"
    TICKET_A_DINERO = "TICKET_DINERO", "Ticket por dinero"
    OTRO_MEDIO = "OTRO", "Otro medio de juego"
    PREMIO = "PREMIO", "Pago de premio"


class Moneda(models.TextChoices):
    PEN = "PEN", "Soles (S/)"
    USD = "USD", "Dólares (US$)"


class MedioPago(models.TextChoices):
    EFECTIVO = "EFECTIVO", "Efectivo"
    TARJETA = "TARJETA", "Tarjeta de débito / crédito"
    TRANSFERENCIA = "TRANSFERENCIA", "Transferencia bancaria"
    CHEQUE = "CHEQUE", "Cheque"
    PASARELA = "PASARELA", "Billetera digital / Pasarela (Yape, Plin, POS)"
    FICHAS = "FICHAS", "Fichas"
    TICKET = "TICKET", "Ticket TITO"
    ESPECIE = "ESPECIE", "En especie (premio)"
    OTRO = "OTRO", "Otro"


MEDIOS_CON_CUENTA = {MedioPago.TARJETA, MedioPago.TRANSFERENCIA, MedioPago.CHEQUE, MedioPago.PASARELA}


class OrigenFondos(models.TextChoices):
    SALARIO = "SALARIO", "Salario"
    NEGOCIO = "NEGOCIO", "Negocio"
    GANANCIAS = "GANANCIAS", "Ganancias de juego"
    AHORRO = "AHORRO", "Ahorro"
    PREMIO = "PREMIO", "Premio de promoción"
    OTRO = "OTRO", "Otro"


class TipoPromocion(models.TextChoices):
    SORTEO = "SORTEO", "Sorteo"
    RIFA = "RIFA", "Rifa"
    VENTA_CANJE = "VENTA_CANJE", "Venta-canje"
    CANJE_GRATUITO = "CANJE_GRATUITO", "Canje gratuito"
    CONCURSO = "CONCURSO", "Concurso"
    OTRO = "OTRO", "Otra modalidad"


class TipoBeneficiario(models.TextChoices):
    PN = "PN", "Persona natural"
    PJ = "PJ", "Persona jurídica / ente jurídico"


class EstadoOperacion(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Retenida – requiere supervisor"
    REGISTRADA = "REGISTRADA", "Registrada"
    RECHAZADA = "RECHAZADA", "Rechazada (Art. 23)"
    BLOQUEADA = "BLOQUEADA", "Detenida por coincidencia en listas"


class Operacion(models.Model):
    """Registro de Operaciones – Art. 32 y 33 (incluye el módulo de premios, antes REGAP)."""
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    sincronizado_en = models.DateTimeField(null=True, blank=True, editable=False)
    correlativo = models.CharField(max_length=20, unique=True, null=True, editable=False)
    tipo = models.CharField("tipo de operación", max_length=6, choices=TipoOperacion.choices)
    modalidad = models.CharField(max_length=14, choices=Modalidad.choices)
    fecha_hora = models.DateTimeField("fecha y hora", default=timezone.now, db_index=True)
    sala = models.ForeignKey("core.Sala", on_delete=models.PROTECT, related_name="operaciones")
    lugar = models.CharField("lugar de la operación", max_length=60, help_text="Caja N°, mesa, ánfora, etc.")
    cajero = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="operaciones")
    cliente = models.ForeignKey("clientes.Cliente", on_delete=models.PROTECT, related_name="operaciones")

    # Fotografía de los datos de la persona al momento de la operación (Art. 32.4)
    cliente_nombre = models.CharField(max_length=230, editable=False)
    cliente_tipo_documento = models.CharField(max_length=4, editable=False)
    cliente_numero_documento = models.CharField(max_length=20, editable=False)
    cliente_edad = models.PositiveSmallIntegerField(editable=False)
    cliente_nacionalidad = models.CharField(max_length=60, editable=False)
    cliente_domicilio = models.CharField(max_length=260, editable=False)
    condicion_pep = models.CharField(max_length=10, choices=CondicionPEP.choices, editable=False)
    regimen = models.CharField(max_length=10, choices=Regimen.choices, editable=False)

    # Canje
    monto = models.DecimalField(max_digits=14, decimal_places=2)
    moneda = models.CharField(max_length=3, choices=Moneda.choices, default=Moneda.PEN)
    tipo_cambio = models.DecimalField(max_digits=8, decimal_places=4, editable=False)
    monto_pen = models.DecimalField("monto en S/", max_digits=14, decimal_places=2, editable=False)
    medio_pago = models.CharField("medio de pago", max_length=14, choices=MedioPago.choices, default=MedioPago.EFECTIVO)
    entidad_financiera = models.CharField(max_length=80, blank=True)
    numero_cuenta = models.CharField("N° de cuenta / CCI a nombre del cliente", max_length=30, blank=True)
    origen_fondos = models.CharField("origen de los fondos", max_length=10, choices=OrigenFondos.choices)
    origen_fondos_detalle = models.CharField("detalle del origen", max_length=200, blank=True)

    # Premios
    tipo_promocion = models.CharField("tipo de promoción", max_length=15, choices=TipoPromocion.choices, blank=True)
    nombre_promocion = models.CharField("nombre de la promoción", max_length=150, blank=True)
    descripcion_premio = models.CharField("identificación del premio", max_length=200, blank=True)
    premio_en_especie = models.BooleanField("premio en especie", default=False)
    acta_entrega = models.FileField("acta de entrega firmada", upload_to=ruta_sustento_operacion,
                                    validators=[validar_archivo], blank=True)

    # Beneficiario (Art. 21)
    a_favor_propio = models.BooleanField("la operación es a favor del propio cliente", default=True)
    beneficiario_tipo = models.CharField("tipo de beneficiario", max_length=2, choices=TipoBeneficiario.choices, blank=True)
    beneficiario_nombre = models.CharField("nombre / razón social", max_length=200, blank=True)
    beneficiario_documento = models.CharField("documento / RUC", max_length=20, blank=True)
    beneficiario_es_pep = models.BooleanField("el beneficiario es PEP", default=False)
    beneficiario_final = models.CharField("beneficiario final (D. Leg. 1372)", max_length=250, blank=True)
    autorizacion_tercero = models.FileField("poder notarial", upload_to=ruta_sustento_operacion,
                                            validators=[validar_archivo], blank=True)

    # Evaluación automática
    acumulado_dia_pen = models.DecimalField(max_digits=14, decimal_places=2, default=0, editable=False)
    supera_umbral_interno = models.BooleanField(default=False, editable=False)
    supera_umbral_normativo = models.BooleanField(default=False, editable=False,
                                                  help_text="Se remite a la UIF-Perú en la estructura del RO.")
    requiere_supervisor = models.BooleanField(default=False, editable=False)
    motivos_supervisor = models.TextField(blank=True, editable=False)
    requiere_acta = models.BooleanField(default=False, editable=False)
    dj_vigente_al_registrar = models.BooleanField(default=False, editable=False)

    estado = models.CharField(max_length=10, choices=EstadoOperacion.choices, default=EstadoOperacion.REGISTRADA)
    aprobado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name="operaciones_aprobadas")
    aprobado_en = models.DateTimeField(null=True, blank=True)
    observacion = models.TextField("observación", blank=True)

    contingencia = models.BooleanField("digitalizada desde formato de contingencia (Anexo VII)", default=False)
    envio = models.ForeignKey("operaciones.EnvioRO", on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="operaciones")
    conservar_hasta = models.DateField(editable=False)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_hora"]
        verbose_name = "operación (RO)"
        verbose_name_plural = "registro de operaciones"
        indexes = [
            models.Index(fields=["cliente", "fecha_hora"]),
            models.Index(fields=["sala", "fecha_hora"]),
            models.Index(fields=["estado"]),
            models.Index(fields=["supera_umbral_normativo", "fecha_hora"]),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(monto__gt=0), name="ck_operacion_monto_positivo"),
        ]
        permissions = [("exportar_ro", "Puede exportar el RO")]

    def __str__(self):
        return f"{self.correlativo or 'RO'} · {self.cliente_nombre} · S/ {self.monto_pen:,.2f}"

    @property
    def es_premio(self):
        return self.tipo == TipoOperacion.PREMIO

    def save(self, *args, **kwargs):
        if not self.conservar_hasta:
            self.conservar_hasta = reglas.fin_conservacion(timezone.localtime(self.fecha_hora).date())
        super().save(*args, **kwargs)
        if not self.correlativo:
            anio = timezone.localtime(self.fecha_hora).year
            self.correlativo = f"RO-{anio}-{self.pk:07d}"
            type(self).objects.filter(pk=self.pk).update(correlativo=self.correlativo)


class TipoAlerta(models.TextChoices):
    LISTA_CSNU = "LISTA_CSNU", "Coincidencia con listas CSNU"
    LISTA_OTRAS = "LISTA_OTRAS", "Coincidencia con listas que contribuyen"
    PEP_REFORZADO = "PEP_REFORZADO", "Operación de cliente en régimen reforzado"
    MONTO_ALTO = "MONTO_ALTO", "Monto ≥ umbral de supervisor"
    ACUMULADO = "ACUMULADO", "Acumulado diario supera umbral"
    FRACCIONAMIENTO = "FRACCIONAMIENTO", "Posible fraccionamiento"
    GANADOR_REITERADO = "GANADOR_REITERADO", "Ganador reiterado"
    CAMBIO_PATRON = "CAMBIO_PATRON", "Cambio abrupto de patrón"
    INGRESOS = "INGRESOS", "Juego incompatible con ingresos"
    PAGO_TERCERO = "PAGO_TERCERO", "Pago a tercero"
    DJ_NO_VIGENTE = "DJ_NO_VIGENTE", "Declaración jurada no vigente"


class Criticidad(models.TextChoices):
    BAJA = "BAJA", "Baja"
    MEDIA = "MEDIA", "Media"
    ALTA = "ALTA", "Alta"
    CRITICA = "CRITICA", "Crítica"


class EstadoAlerta(models.TextChoices):
    NUEVA = "NUEVA", "Nueva"
    DESCARTADA = "DESCARTADA", "Revisada – sin observación"
    ESCALADA = "ESCALADA", "Escalada a operación inusual"


class Alerta(models.Model):
    """Señales de alerta parametrizadas (Art. 37.2 / Anexo VI). La alerta obliga a analizar (Art. 37.3)."""
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    sincronizado_en = models.DateTimeField(null=True, blank=True, editable=False)
    tipo = models.CharField(max_length=18, choices=TipoAlerta.choices)
    criticidad = models.CharField(max_length=8, choices=Criticidad.choices, default=Criticidad.MEDIA)
    operacion = models.ForeignKey(Operacion, on_delete=models.CASCADE, null=True, blank=True, related_name="alertas")
    cliente = models.ForeignKey("clientes.Cliente", on_delete=models.PROTECT, related_name="alertas")
    descripcion = models.CharField(max_length=300)
    estado = models.CharField(max_length=10, choices=EstadoAlerta.choices, default=EstadoAlerta.NUEVA)
    revisada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                     related_name="+")
    revisada_en = models.DateTimeField(null=True, blank=True)
    comentario = models.TextField(blank=True)
    creada_en = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-creada_en"]
        indexes = [models.Index(fields=["estado", "criticidad"])]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.cliente}"


class ConclusionInusual(models.TextChoices):
    EN_ANALISIS = "EN_ANALISIS", "En análisis"
    NO_SOSPECHOSA = "NO_SOSPECHOSA", "No sospechosa"
    SOSPECHOSA = "SOSPECHOSA", "Sospechosa – ROS"


class CondicionParticipante(models.TextChoices):
    JUGADOR = "JUGADOR", "Jugador"
    GANADOR = "GANADOR", "Ganador"
    OTRO = "OTRO", "Otro"


class FuenteSenal(models.TextChoices):
    PORTAL = "PORTAL", "Portal PLAFT / ROSEL"
    EMPRESA = "EMPRESA", "Identificada por la Empresa"


class OperacionInusual(models.Model):
    """Anexo VIII (reporte interno) + Art. 39 (registro y sustento del análisis del OC)."""
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    sincronizado_en = models.DateTimeField(null=True, blank=True, editable=False)
    codigo = models.CharField(max_length=20, unique=True, null=True, editable=False)
    # Reporte interno (Anexo VIII)
    fecha_hora_deteccion = models.DateTimeField(default=timezone.now)
    sala = models.ForeignKey("core.Sala", on_delete=models.PROTECT, related_name="inusuales")
    detectado_por = models.CharField("quién detecta (nombre)", max_length=120)
    cargo_detector = models.CharField("cargo", max_length=80)
    reportado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    cliente = models.ForeignKey("clientes.Cliente", on_delete=models.PROTECT, null=True, blank=True,
                                related_name="inusuales")
    cliente_no_identificado = models.CharField("cliente (si no está registrado)", max_length=200, blank=True)
    operacion = models.ForeignKey(Operacion, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name="inusuales")
    tipo_operacion = models.CharField("tipo de operación", max_length=120)
    monto = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    moneda = models.CharField(max_length=3, choices=Moneda.choices, default=Moneda.PEN)
    medio_pago = models.CharField("medio de pago", max_length=14, choices=MedioPago.choices, blank=True)
    forma_pago = models.CharField("forma de pago", max_length=80, blank=True)
    origen_fondos = models.CharField("origen de los fondos", max_length=200, blank=True)
    numero_comprobante = models.CharField("N° de comprobante o cuenta", max_length=40, blank=True)
    condicion_participante = models.CharField("condición en la operación", max_length=8, choices=CondicionParticipante.choices,
                                              default=CondicionParticipante.JUGADOR)
    descripcion_hechos = models.TextField("descripción de los hechos en orden cronológico")
    senales_alerta = models.TextField("señales de alerta observadas (Anexo VI)")
    fuente_senal = models.CharField("fuente de la señal", max_length=8, choices=FuenteSenal.choices, default=FuenteSenal.EMPRESA)
    realizada = models.BooleanField("la operación se realizó (no sólo se intentó)", default=True)
    evidencia = models.FileField(upload_to=ruta_evidencia_inusual, validators=[validar_archivo], blank=True)
    evidencia_descripcion = models.CharField("evidencia disponible (video, tickets…)", max_length=200, blank=True)
    alertas = models.ManyToManyField(Alerta, blank=True, related_name="inusuales")
    # Uso exclusivo del OC
    recibido_en = models.DateTimeField(null=True, blank=True)
    analisis = models.TextField(blank=True)
    conclusion = models.CharField(max_length=14, choices=ConclusionInusual.choices,
                                  default=ConclusionInusual.EN_ANALISIS)
    argumentos = models.TextField("argumentos de la calificación", blank=True)
    motivo_exceso_plazo = models.TextField(blank=True)
    calificada_en = models.DateTimeField(null=True, blank=True)
    numero_ros = models.CharField("N° de ROS", max_length=40, blank=True)
    ros_enviado_en = models.DateTimeField(null=True, blank=True)
    constancia_ros = models.FileField(
        "constancia / cargo de recepción UIF (SISDEL)",
        upload_to=ruta_evidencia_inusual,
        validators=[validar_archivo],
        blank=True,
        null=True,
    )
    acciones = models.TextField("acciones adoptadas", blank=True)
    conservar_hasta = models.DateField(editable=False)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_hora_deteccion"]
        verbose_name = "operación inusual"
        verbose_name_plural = "operaciones inusuales"

    def __str__(self):
        return self.codigo or "Operación inusual"

    @property
    def plazo_calificacion(self):
        return reglas.plazo_calificacion(self.fecha_hora_deteccion)

    @property
    def fecha_limite_calificacion(self):
        f_base = timezone.localtime(self.recibido_en or self.fecha_hora_deteccion).date()
        return reglas.sumar_dias_habiles(f_base, reglas.DIAS_PLAZO_CALIFICACION)

    @property
    def dias_habiles_restantes(self) -> int:
        hoy = timezone.localdate()
        return reglas.contar_dias_habiles(hoy, self.fecha_limite_calificacion)

    @property
    def semaforo_plazo(self) -> dict:
        """
        Art. 40.2: Plazo máximo de 15 días hábiles para calificar.
        Retorna diccionario con clases CSS, etiqueta y nivel de alerta.
        """
        if self.conclusion != ConclusionInusual.EN_ANALISIS:
            return {
                "color": "gris",
                "estado": "CALIFICADA",
                "badge_class": "bg-slate-100 text-slate-700 ring-1 ring-slate-300",
                "texto": f"Calificada: {self.get_conclusion_display()}",
                "dias": 0,
            }

        dias = self.dias_habiles_restantes
        if dias < 0:
            return {
                "color": "rojo",
                "estado": "VENCIDO",
                "badge_class": "bg-rose-100 text-rose-800 ring-1 ring-rose-400 font-bold animate-pulse",
                "texto": f"Vencido hace {abs(dias)} d.h.",
                "dias": dias,
            }
        elif dias <= 3:
            return {
                "color": "rojo_alerta",
                "estado": "URGENTE",
                "badge_class": "bg-rose-50 text-rose-700 ring-1 ring-rose-300 font-semibold",
                "texto": f"¡Urgente! {dias} d.h.",
                "dias": dias,
            }
        elif dias <= 6:
            return {
                "color": "amarillo",
                "estado": "POR_VENCER",
                "badge_class": "bg-amber-100 text-amber-800 ring-1 ring-amber-400 font-medium",
                "texto": f"{dias} d.h. restantes",
                "dias": dias,
            }
        else:
            return {
                "color": "verde",
                "estado": "EN_PLAZO",
                "badge_class": "bg-emerald-100 text-emerald-800 ring-1 ring-emerald-400 font-medium",
                "texto": f"{dias} d.h. restantes",
                "dias": dias,
            }

    @property
    def plazo_vencido(self) -> bool:
        return self.conclusion == ConclusionInusual.EN_ANALISIS and self.dias_habiles_restantes < 0

    @property
    def plazo_ros(self):
        return reglas.plazo_envio_ros(self.calificada_en) if self.calificada_en else None

    @property
    def horas_restantes_ros(self) -> float | None:
        if self.conclusion != ConclusionInusual.SOSPECHOSA or not self.calificada_en:
            return None
        limite = self.calificada_en + timedelta(hours=reglas.HORAS_PLAZO_ROS)
        delta = limite - timezone.now()
        return delta.total_seconds() / 3600.0

    @property
    def ros_pendiente(self) -> bool:
        return self.conclusion == ConclusionInusual.SOSPECHOSA and not self.ros_enviado_en

    def save(self, *args, **kwargs):
        if not self.conservar_hasta:
            self.conservar_hasta = reglas.fin_conservacion(timezone.localtime(self.fecha_hora_deteccion).date())
        super().save(*args, **kwargs)
        if not self.codigo:
            self.codigo = f"OI-{timezone.localtime(self.fecha_hora_deteccion).year}-{self.pk:05d}"
            type(self).objects.filter(pk=self.pk).update(codigo=self.codigo)


class EnvioRO(models.Model):
    """Art. 34: remisión del RO a la UIF-Perú (Portal PLAFT) y a la DGJCMT con constancia."""
    desde = models.DateField()
    hasta = models.DateField()
    destinatario = models.CharField(max_length=10, choices=[("UIF", "UIF-Perú (Portal PLAFT)"),
                                                            ("DGJCMT", "DGJCMT – MINCETUR")])
    numero_registros = models.PositiveIntegerField(default=0)
    generado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    generado_en = models.DateTimeField(auto_now_add=True)
    constancia = models.FileField("constancia de envío", upload_to=ruta_sustento_operacion,
                                  validators=[validar_archivo], blank=True)
    enviado_en = models.DateTimeField(null=True, blank=True)
    observaciones = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ["-generado_en"]
        verbose_name = "envío del RO"
        verbose_name_plural = "envíos del RO"

    def __str__(self):
        return f"RO {self.desde:%d/%m/%Y}–{self.hasta:%d/%m/%Y} → {self.get_destinatario_display()}"
