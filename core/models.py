import uuid
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator
from django.db import models

from . import reglas
from .archivos import ruta_plantilla, validar_archivo


class Rol(models.TextChoices):
    CAJERO = "CAJERO", "Cajero"
    SUPERVISOR = "SUPERVISOR", "Supervisor / Administrador de sala"
    ADMINISTRADOR = "ADMINISTRADOR", "Administrador (apoyo del OC)"
    OFICIAL = "OFICIAL", "Oficial de Cumplimiento"
    RRHH = "RRHH", "Recursos Humanos"
    GERENCIA = "GERENCIA", "Gerencia General"
    AUDITOR = "AUDITOR", "Auditoría interna (consulta)"


class Empresa(models.Model):
    """Empresa jurídica titular o explotadora de salas de juego (Sujeto Obligado UIF)."""
    razon_social = models.CharField("razón social", max_length=150, unique=True)
    nombre_comercial = models.CharField("nombre comercial", max_length=120, blank=True)
    ruc = models.CharField("RUC", max_length=11, unique=True)
    codigo_uif = models.CharField("código de sujeto obligado UIF", max_length=30, blank=True)
    direccion_fiscal = models.CharField("dirección fiscal", max_length=200, blank=True)
    correo = models.EmailField("correo de la empresa / PLAFT", blank=True,
                               help_text="Correo institucional de la empresa para notificaciones y alertas PLAFT.")
    logo = models.FileField("logotipo corporativo", upload_to="empresas/logos/", blank=True, null=True,
                            validators=[validar_archivo],
                            help_text="Logotipo de la empresa (PNG o JPG) para membretes oficiales.")
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "empresa"
        verbose_name_plural = "empresas"
        ordering = ["razon_social"]

    def __str__(self):
        return f"{self.razon_social} (RUC {self.ruc})"


class Usuario(AbstractUser):
    rol = models.CharField(max_length=15, choices=Rol.choices, default=Rol.CAJERO)
    codigo_interno = models.CharField(
        "código interno", max_length=20, blank=True,
        help_text="Código del cajero/usuario que figura en el RO (Anexo VII). No es el código secreto UIF.",
    )
    sala = models.ForeignKey("core.Sala", on_delete=models.PROTECT, null=True, blank=True,
                             related_name="usuarios", help_text="Sala asignada (cajeros y supervisores).")
    pin_autorizacion = models.CharField(
        "PIN / Token de aprobación", max_length=128, blank=True,
        help_text="PIN o clave cifrada para autorizar operaciones retenidas directamente en caja.",
    )

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"

    def tiene_rol(self, *roles) -> bool:
        return self.is_superuser or self.rol in roles

    @property
    def es_oficial(self) -> bool:
        return self.tiene_rol(Rol.OFICIAL)

    @property
    def es_apoyo_oficial(self) -> bool:
        return self.tiene_rol(Rol.OFICIAL, Rol.ADMINISTRADOR)

    @property
    def rol_display(self) -> str:
        if self.is_superuser:
            return "Admin. Sistema"
        return self.get_rol_display()

    def set_pin(self, raw_pin: str):
        from django.contrib.auth.hashers import make_password
        self.pin_autorizacion = make_password(str(raw_pin).strip())

    def check_pin(self, raw_pin: str) -> bool:
        from django.contrib.auth.hashers import check_password
        raw = str(raw_pin).strip()
        if not self.pin_autorizacion:
            return self.check_password(raw)
        return check_password(raw, self.pin_autorizacion)


class TipoSala(models.TextChoices):
    CASINO = "CASINO", "Casino"
    TRAGAMONEDAS = "TRAGAMONEDAS", "Máquinas tragamonedas"
    AMBOS = "AMBOS", "Casino y tragamonedas"


class NivelRiesgo(models.TextChoices):
    BAJO = "BAJO", "Bajo"
    MEDIO = "MEDIO", "Medio"
    ALTO = "ALTO", "Alto"
    MUY_ALTO = "MUY_ALTO", "Muy alto"


class Sala(models.Model):
    """Anexo X – Registro de salas de juego."""
    empresa = models.ForeignKey(Empresa, on_delete=models.PROTECT, null=True, blank=True,
                                related_name="salas", verbose_name="empresa titular",
                                help_text="Empresa jurídica titular o explotadora de la sala.")
    nombre = models.CharField("nombre comercial", max_length=120, unique=True)
    direccion = models.CharField(max_length=200)
    distrito = models.CharField(max_length=80)
    provincia = models.CharField(max_length=80)
    departamento = models.CharField("región / departamento", max_length=80)
    tipo = models.CharField(max_length=14, choices=TipoSala.choices)
    numero_maquinas = models.PositiveIntegerField("N° de máquinas autorizadas", default=0)
    numero_mesas = models.PositiveIntegerField("N° de mesas autorizadas", default=0)
    resolucion_mincetur = models.CharField("resolución MINCETUR", max_length=60, blank=True)
    fecha_inicio = models.DateField("fecha de inicio", null=True, blank=True)
    nivel_riesgo = models.CharField("nivel de riesgo de la zona", max_length=10,
                                    choices=NivelRiesgo.choices, default=NivelRiesgo.MEDIO)
    correo = models.EmailField("correo de la sala / caja", blank=True,
                               help_text="Correo oficial de la sala para identificar de dónde proviene la información.")
    telefono = models.CharField("teléfono de la sala", max_length=30, blank=True)
    activa = models.BooleanField(default=True)
    temporalmente_cerrada = models.BooleanField(default=False)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

    @property
    def zona_riesgo_alto_normativa(self) -> bool:
        return self.departamento.strip().upper() in reglas.DEPARTAMENTOS_RIESGO_ALTO

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.zona_riesgo_alto_normativa and self.nivel_riesgo in (NivelRiesgo.BAJO, NivelRiesgo.MEDIO):
            raise ValidationError({"nivel_riesgo": "Las salas en esta región se califican como mínimo en riesgo alto (Anexo X)."})


class ParametroMensual(models.Model):
    """
    Art. 32.3: el OC registra el primer día hábil de cada mes el promedio de los
    tipos de cambio de venta diarios del mes anterior publicados por la SBS.
    """
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    periodo = models.DateField(unique=True, help_text="Primer día del mes al que aplica.")
    tipo_cambio_promedio = models.DecimalField(
        "TC promedio venta SBS (mes anterior)", max_digits=8, decimal_places=4,
        validators=[MinValueValidator(Decimal("0.0001"))])
    umbral_usd = models.DecimalField("umbral normativo (US$)", max_digits=12, decimal_places=2,
                                     default=reglas.UMBRAL_NORMATIVO_USD)
    umbral_interno_pen = models.DecimalField("umbral interno (S/)", max_digits=12, decimal_places=2,
                                             default=reglas.UMBRAL_INTERNO_PEN)
    umbral_supervisor_pen = models.DecimalField("umbral de aprobación de supervisor (S/)", max_digits=12,
                                                decimal_places=2, default=reglas.UMBRAL_SUPERVISOR_PEN)
    fuente = models.CharField(max_length=200, default="SBS – Tipo de cambio promedio ponderado venta")
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    registrado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-periodo"]
        verbose_name = "parámetro mensual"
        verbose_name_plural = "parámetros mensuales"

    def __str__(self):
        return f"{self.periodo:%m/%Y} · TC {self.tipo_cambio_promedio}"

    def save(self, *args, **kwargs):
        self.periodo = reglas.periodo_de(self.periodo)
        super().save(*args, **kwargs)

    @property
    def umbral_normativo_pen(self) -> Decimal:
        return reglas.umbral_normativo_en_soles(self.tipo_cambio_promedio, self.umbral_usd)


class TipoLista(models.TextChoices):
    CSNU = "CSNU", "CSNU – sanciones financieras dirigidas (Art. 29.1)"
    OFAC = "OFAC", "OFAC (Art. 29.2)"
    UE = "UE", "Terroristas Unión Europea (Art. 29.2)"
    CSNU_OTRAS = "CSNU_OTRAS", "Otras resoluciones CSNU (Art. 29.2)"
    INTERNA = "INTERNA", "Interna / requisitorias (Art. 29.3)"


class ListaVigilancia(models.Model):
    """Personas de listas que se verifican antes de cada operación (Título VI)."""
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    tipo_lista = models.CharField(max_length=12, choices=TipoLista.choices)
    nombre = models.CharField(max_length=200, db_index=True)
    numero_documento = models.CharField(max_length=30, blank=True, db_index=True)
    nacionalidad = models.CharField(max_length=60, blank=True)
    referencia = models.CharField(max_length=120, blank=True, help_text="Identificador en la lista de origen.")
    activo = models.BooleanField(default=True)
    cargado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "registro de lista de vigilancia"
        verbose_name_plural = "listas de vigilancia"
        indexes = [models.Index(fields=["tipo_lista", "activo"])]

    def __str__(self):
        return f"{self.get_tipo_lista_display()}: {self.nombre}"

    @property
    def es_csnu(self) -> bool:
        return self.tipo_lista == TipoLista.CSNU


class TipoPlantilla(models.TextChoices):
    SBS_DJ_GENERAL = "SBS_DJ_GENERAL", "Formato SBS – DJ cliente régimen general (Art. 18.2)"
    SBS_DJ_REFORZADO = "SBS_DJ_REFORZADO", "Formato SBS – DJ cliente régimen reforzado"
    SBS_DJ_PERSONAL = "SBS_DJ_PERSONAL", "Modelo SBS – DJ directores y trabajadores"
    MANUAL = "MANUAL", "Manual PLAFT vigente"
    CODIGO = "CODIGO", "Código de Conducta"
    OTRO = "OTRO", "Otro"


class PlantillaFormato(models.Model):
    """Formatos oficiales que el OC descarga del Portal PLAFT y pone a disposición de las salas."""
    tipo = models.CharField(max_length=20, choices=TipoPlantilla.choices)
    nombre = models.CharField(max_length=150)
    version = models.CharField(max_length=20, blank=True)
    archivo = models.FileField(upload_to=ruta_plantilla, validators=[validar_archivo])
    vigente = models.BooleanField(default=True)
    subido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    subido_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["tipo", "-subido_en"]
        verbose_name = "plantilla de formato"
        verbose_name_plural = "plantillas de formatos"

    def __str__(self):
        return self.nombre


class BitacoraAcceso(models.Model):
    """Art. 35.4: acceso restringido por roles, con registro de accesos."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    metodo = models.CharField(max_length=8)
    ruta = models.CharField(max_length=300)
    estado_http = models.PositiveSmallIntegerField(null=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "registro de acceso"
        verbose_name_plural = "bitácora de accesos"


class ConfiguracionSistema(models.Model):
    """Configuración general del aplicativo, notificaciones por correo y alertas."""
    # Correo / Servidor SMTP
    smtp_activo = models.BooleanField("habilitar notificaciones por correo", default=False)
    smtp_host = models.CharField("servidor SMTP", max_length=120, blank=True, default="smtp.gmail.com")
    smtp_port = models.PositiveIntegerField("puerto SMTP", default=587)
    smtp_usuario = models.CharField("usuario / correo remitente", max_length=120, blank=True)
    smtp_password = models.CharField("contraseña / app password", max_length=120, blank=True)
    smtp_use_tls = models.BooleanField("usar TLS", default=True)
    smtp_use_ssl = models.BooleanField("usar SSL", default=False)

    # Destinatarios y disparadores de alertas
    correo_oficial = models.CharField(
        "correos para alertas críticas (separados por coma)", max_length=250, blank=True,
        help_text="Reciben alertas automáticas ante listas vinculantes (CSNU) u operaciones retenidas.",
    )
    notificar_coincidencia_listas = models.BooleanField("notificar coincidencias con listas", default=True)
    notificar_operacion_retenida = models.BooleanField("notificar operaciones retenidas de supervisor", default=True)
    notificar_inusuales = models.BooleanField("notificar reportes de operaciones inusuales", default=True)

    class Meta:
        verbose_name = "configuración del sistema"
        verbose_name_plural = "configuración del sistema"

    def __str__(self):
        return "Configuración del Sistema"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def set_smtp_password(self, raw: str):
        from .cifrado import cifrar
        self.smtp_password = cifrar(raw)

    def get_smtp_password(self) -> str:
        from .cifrado import descifrar
        return descifrar(self.smtp_password)


def enviar_notificacion_email(asunto: str, cuerpo: str, destinatarios: list = None, sala=None, empresa=None) -> bool:
    """
    Envía un correo usando los parámetros SMTP configurados en ConfiguracionSistema.
    Incluye en los destinatarios el correo de la Empresa y de la Sala para identificar
    con precisión el origen de la información.
    """
    import logging
    log = logging.getLogger("plaft")
    try:
        config = ConfiguracionSistema.get_solo()
        if not config.smtp_activo:
            return False

        lista_dest = list(destinatarios or [])
        if not lista_dest and config.correo_oficial:
            lista_dest = [c.strip() for c in config.correo_oficial.split(",") if c.strip()]

        # Incluir correo de la empresa si está configurado
        emp = empresa or (sala.empresa if sala and getattr(sala, "empresa", None) else None)
        if emp and getattr(emp, "correo", None) and emp.correo.strip():
            c_emp = emp.correo.strip()
            if c_emp not in lista_dest:
                lista_dest.append(c_emp)

        # Incluir correo de la sala para identificar y notificar a la caja/sala
        if sala and getattr(sala, "correo", None) and sala.correo.strip():
            c_sala = sala.correo.strip()
            if c_sala not in lista_dest:
                lista_dest.append(c_sala)

        if not lista_dest:
            return False

        from django.core.mail.backends.smtp import EmailBackend
        from django.core.mail import EmailMessage

        backend = EmailBackend(
            host=config.smtp_host,
            port=config.smtp_port,
            username=config.smtp_usuario,
            password=config.get_smtp_password(),
            use_tls=config.smtp_use_tls,
            use_ssl=config.smtp_use_ssl,
            timeout=10,
        )

        # Prefijo identificador de procedencia
        prefijo_origen = ""
        if emp:
            prefijo_origen += f"[{emp.razon_social}] "
        if sala:
            prefijo_origen += f"[{sala.nombre}] "

        email = EmailMessage(
            subject=f"[PLAFT] {prefijo_origen}{asunto}",
            body=cuerpo,
            from_email=config.smtp_usuario or "no-reply@plaft.com",
            to=lista_dest,
            connection=backend,
        )
        email.send(fail_silently=False)
        return True
    except Exception as exc:
        log.warning("Fallo al enviar correo de notificación PLAFT: %s", exc)
        return False


def ejecutar_cruce_listas_total() -> tuple[int, int]:
    """
    Art. 29.4: Cruza clientes y colaboradores contra las listas de vigilancia activas.
    Retorna (alertas_clientes, coincidencias_colaboradores).
    """
    from clientes.models import Cliente
    from operaciones.models import Alerta, Criticidad, TipoAlerta
    from operaciones.services import buscar_en_listas
    from personal.models import Colaborador

    n_cli = 0
    n_per = 0

    for c in Cliente.objects.all().iterator():
        for m in buscar_en_listas(c.nombre_completo, c.numero_documento):
            tipo = TipoAlerta.LISTA_CSNU if m.es_csnu else TipoAlerta.LISTA_OTRAS
            existe = Alerta.objects.filter(cliente=c, tipo=tipo, descripcion__contains=m.nombre,
                                           estado="NUEVA").exists()
            if not existe:
                Alerta.objects.create(
                    cliente=c, tipo=tipo,
                    criticidad=Criticidad.CRITICA if m.es_csnu else Criticidad.ALTA,
                    descripcion=f"Cruce periódico: coincidencia con {m.get_tipo_lista_display()}: {m.nombre}"[:300]
                )
                n_cli += 1
            if m.es_csnu and not c.bloqueado:
                c.bloqueado = True
                c.motivo_bloqueo = "Posible coincidencia CSNU en cruce periódico – pendiente de análisis del OC"
                c.save(update_fields=["bloqueado", "motivo_bloqueo"])

    for p in Colaborador.objects.all().iterator():
        for _m in buscar_en_listas(p.nombre_completo, p.numero_documento):
            n_per += 1

    return n_cli, n_per
