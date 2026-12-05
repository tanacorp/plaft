import uuid
from django.db import migrations, models


def poblar_uuids(apps, schema_editor):
    cursor = schema_editor.connection.cursor()
    for tabla in ("operaciones_alerta", "operaciones_operacion", "operaciones_operacioninusual"):
        cursor.execute(f"SELECT id FROM {tabla} WHERE uuid IS NULL")
        for (pk,) in cursor.fetchall():
            cursor.execute(f"UPDATE {tabla} SET uuid = %s WHERE id = %s", [str(uuid.uuid4()), pk])


class Migration(migrations.Migration):

    dependencies = [
        ('operaciones', '0003_alter_operacion_medio_pago_and_more'),
    ]

    operations = [
        migrations.AddField(model_name='alerta', name='sincronizado_en',
                            field=models.DateTimeField(blank=True, editable=False, null=True)),
        migrations.AddField(model_name='operacion', name='sincronizado_en',
                            field=models.DateTimeField(blank=True, editable=False, null=True)),
        migrations.AddField(model_name='operacioninusual', name='sincronizado_en',
                            field=models.DateTimeField(blank=True, editable=False, null=True)),
        migrations.AddField(model_name='alerta', name='uuid',
                            field=models.UUIDField(editable=False, null=True)),
        migrations.AddField(model_name='operacion', name='uuid',
                            field=models.UUIDField(editable=False, null=True)),
        migrations.AddField(model_name='operacioninusual', name='uuid',
                            field=models.UUIDField(editable=False, null=True)),
        migrations.RunPython(poblar_uuids, migrations.RunPython.noop),
        migrations.RunSQL(
            "CREATE UNIQUE INDEX operaciones_alerta_uuid_uniq ON operaciones_alerta (uuid);",
            reverse_sql="DROP INDEX IF EXISTS operaciones_alerta_uuid_uniq;",
        ),
        migrations.RunSQL(
            "CREATE UNIQUE INDEX operaciones_operacion_uuid_uniq ON operaciones_operacion (uuid);",
            reverse_sql="DROP INDEX IF EXISTS operaciones_operacion_uuid_uniq;",
        ),
        migrations.RunSQL(
            "CREATE UNIQUE INDEX operaciones_inusual_uuid_uniq ON operaciones_operacioninusual (uuid);",
            reverse_sql="DROP INDEX IF EXISTS operaciones_inusual_uuid_uniq;",
        ),
    ]
