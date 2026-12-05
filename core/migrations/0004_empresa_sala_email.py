from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_configuracionsistema"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="bitacoraacceso",
            options={
                "ordering": ["-fecha"],
                "verbose_name": "registro de acceso",
                "verbose_name_plural": "bitácora de accesos",
            },
        ),
        migrations.AddField(
            model_name="empresa",
            name="correo",
            field=models.EmailField(
                blank=True,
                help_text="Correo institucional de la empresa para notificaciones y alertas PLAFT.",
                max_length=254,
                verbose_name="correo de la empresa / PLAFT",
            ),
        ),
        migrations.AddField(
            model_name="sala",
            name="correo",
            field=models.EmailField(
                blank=True,
                help_text="Correo oficial de la sala para identificar de dónde proviene la información.",
                max_length=254,
                verbose_name="correo de la sala / caja",
            ),
        ),
        migrations.AddField(
            model_name="sala",
            name="telefono",
            field=models.CharField(
                blank=True, max_length=30, verbose_name="teléfono de la sala"
            ),
        ),
    ]

