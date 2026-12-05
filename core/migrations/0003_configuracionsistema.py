from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0002_empresa_pin"),
    ]

    operations = [
        migrations.CreateModel(
            name="ConfiguracionSistema",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "smtp_activo",
                    models.BooleanField(
                        default=False, verbose_name="habilitar notificaciones por correo"
                    ),
                ),
                (
                    "smtp_host",
                    models.CharField(
                        blank=True,
                        default="smtp.gmail.com",
                        max_length=120,
                        verbose_name="servidor SMTP",
                    ),
                ),
                (
                    "smtp_port",
                    models.PositiveIntegerField(default=587, verbose_name="puerto SMTP"),
                ),
                (
                    "smtp_usuario",
                    models.CharField(
                        blank=True,
                        max_length=120,
                        verbose_name="usuario / correo remitente",
                    ),
                ),
                (
                    "smtp_password",
                    models.CharField(
                        blank=True,
                        max_length=120,
                        verbose_name="contraseña / app password",
                    ),
                ),
                (
                    "smtp_use_tls",
                    models.BooleanField(default=True, verbose_name="usar TLS"),
                ),
                (
                    "smtp_use_ssl",
                    models.BooleanField(default=False, verbose_name="usar SSL"),
                ),
                (
                    "correo_oficial",
                    models.CharField(
                        blank=True,
                        help_text="Reciben alertas automáticas ante listas vinculantes (CSNU) u operaciones retenidas.",
                        max_length=250,
                        verbose_name="correos para alertas críticas (separados por coma)",
                    ),
                ),
                (
                    "notificar_coincidencia_listas",
                    models.BooleanField(
                        default=True,
                        verbose_name="notificar coincidencias con listas",
                    ),
                ),
                (
                    "notificar_operacion_retenida",
                    models.BooleanField(
                        default=True,
                        verbose_name="notificar operaciones retenidas de supervisor",
                    ),
                ),
                (
                    "notificar_inusuales",
                    models.BooleanField(
                        default=True,
                        verbose_name="notificar reportes de operaciones inusuales",
                    ),
                ),
            ],
            options={
                "verbose_name": "configuración del sistema",
                "verbose_name_plural": "configuración del sistema",
            },
        ),
    ]

