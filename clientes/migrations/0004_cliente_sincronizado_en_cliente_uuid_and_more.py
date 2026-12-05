import uuid
from django.db import migrations, models


def poblar_uuids_cliente(apps, schema_editor):
    cursor = schema_editor.connection.cursor()
    cursor.execute("SELECT id FROM clientes_cliente WHERE uuid IS NULL")
    for (pk,) in cursor.fetchall():
        cursor.execute(
            "UPDATE clientes_cliente SET uuid = %s WHERE id = %s",
            [str(uuid.uuid4()), pk]
        )


def poblar_uuids_declaracion(apps, schema_editor):
    cursor = schema_editor.connection.cursor()
    cursor.execute("SELECT id FROM clientes_declaracioncliente WHERE uuid IS NULL")
    for (pk,) in cursor.fetchall():
        cursor.execute(
            "UPDATE clientes_declaracioncliente SET uuid = %s WHERE id = %s",
            [str(uuid.uuid4()), pk]
        )


class Migration(migrations.Migration):

    dependencies = [
        ('clientes', '0003_cliente_documento_identidad_adjunto_cliente_foto'),
    ]

    operations = [
        migrations.AddField(
            model_name='cliente',
            name='sincronizado_en',
            field=models.DateTimeField(blank=True, editable=False,
                                       help_text='Última vez que este registro fue enviado al servidor central.',
                                       null=True),
        ),
        migrations.AddField(
            model_name='declaracioncliente',
            name='sincronizado_en',
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        # Agregar uuid sin default ni unique — SQLite no puede evaluar uuid4() por fila
        migrations.AddField(
            model_name='cliente',
            name='uuid',
            field=models.UUIDField(editable=False, null=True),
        ),
        migrations.AddField(
            model_name='declaracioncliente',
            name='uuid',
            field=models.UUIDField(editable=False, null=True),
        ),
        # Poblar fila por fila con SQL directo
        migrations.RunPython(poblar_uuids_cliente, migrations.RunPython.noop),
        migrations.RunPython(poblar_uuids_declaracion, migrations.RunPython.noop),
        # Crear índice único con SQL directo (evita _remake_table)
        migrations.RunSQL(
            "CREATE UNIQUE INDEX clientes_cliente_uuid_uniq ON clientes_cliente (uuid);",
            reverse_sql="DROP INDEX IF EXISTS clientes_cliente_uuid_uniq;",
        ),
        migrations.RunSQL(
            "CREATE UNIQUE INDEX clientes_declaracion_uuid_uniq ON clientes_declaracioncliente (uuid);",
            reverse_sql="DROP INDEX IF EXISTS clientes_declaracion_uuid_uniq;",
        ),
    ]
