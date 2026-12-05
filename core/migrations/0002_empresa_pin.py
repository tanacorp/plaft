import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Empresa",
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
                    "razon_social",
                    models.CharField(
                        max_length=150, unique=True, verbose_name="razón social"
                    ),
                ),
                (
                    "nombre_comercial",
                    models.CharField(
                        blank=True, max_length=120, verbose_name="nombre comercial"
                    ),
                ),
                (
                    "ruc",
                    models.CharField(max_length=11, unique=True, verbose_name="RUC"),
                ),
                (
                    "codigo_uif",
                    models.CharField(
                        blank=True,
                        max_length=30,
                        verbose_name="código de sujeto obligado UIF",
                    ),
                ),
                (
                    "direccion_fiscal",
                    models.CharField(
                        blank=True, max_length=200, verbose_name="dirección fiscal"
                    ),
                ),
                ("activa", models.BooleanField(default=True)),
            ],
            options={
                "verbose_name": "empresa",
                "verbose_name_plural": "empresas",
                "ordering": ["razon_social"],
            },
        ),
        migrations.AddField(
            model_name="sala",
            name="empresa",
            field=models.ForeignKey(
                blank=True,
                help_text="Empresa jurídica titular o explotadora de la sala.",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="salas",
                to="core.empresa",
                verbose_name="empresa titular",
            ),
        ),
        migrations.AddField(
            model_name="usuario",
            name="pin_autorizacion",
            field=models.CharField(
                blank=True,
                help_text="PIN o clave cifrada para autorizar operaciones retenidas directamente en caja.",
                max_length=128,
                verbose_name="PIN / Token de aprobación",
            ),
        ),
        migrations.AlterField(
            model_name="usuario",
            name="rol",
            field=models.CharField(
                choices=[
                    ("CAJERO", "Cajero"),
                    ("SUPERVISOR", "Supervisor / Administrador de sala"),
                    ("ADMINISTRADOR", "Administrador (apoyo del OC)"),
                    ("OFICIAL", "Oficial de Cumplimiento"),
                    ("RRHH", "Recursos Humanos"),
                    ("GERENCIA", "Gerencia General"),
                    ("AUDITOR", "Auditoría interna (consulta)"),
                ],
                default="CAJERO",
                max_length=15,
            ),
        ),
    ]

