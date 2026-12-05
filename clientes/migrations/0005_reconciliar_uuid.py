from django.db import migrations, models
import uuid


class Migration(migrations.Migration):
    """
    Reconcilia el estado del modelo con la BD.
    Las migraciones 0004 ya crearon los campos uuid (null=True) y los índices únicos
    via RunSQL. Aquí solo actualizamos el estado interno de Django para que coincida
    con los modelos (unique=True, default=uuid.uuid4) sin tocar la BD.
    """

    dependencies = [
        ('clientes', '0004_cliente_sincronizado_en_cliente_uuid_and_more'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[],  # BD ya está correcta
            state_operations=[
                migrations.AlterField(
                    model_name='cliente',
                    name='uuid',
                    field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
                ),
                migrations.AlterField(
                    model_name='declaracioncliente',
                    name='uuid',
                    field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
                ),
            ],
        ),
    ]
