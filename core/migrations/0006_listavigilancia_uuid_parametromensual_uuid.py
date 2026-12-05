import uuid
from django.db import migrations, models


def poblar_uuids(apps, schema_editor):
    cursor = schema_editor.connection.cursor()
    for tabla in ("core_listavigilancia", "core_parametromensual"):
        cursor.execute(f"SELECT id FROM {tabla} WHERE uuid IS NULL")
        for (pk,) in cursor.fetchall():
            cursor.execute(f"UPDATE {tabla} SET uuid = %s WHERE id = %s", [str(uuid.uuid4()), pk])


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0005_empresa_logo'),
    ]

    operations = [
        migrations.AddField(model_name='listavigilancia', name='uuid',
                            field=models.UUIDField(editable=False, null=True)),
        migrations.AddField(model_name='parametromensual', name='uuid',
                            field=models.UUIDField(editable=False, null=True)),
        migrations.RunPython(poblar_uuids, migrations.RunPython.noop),
        migrations.RunSQL(
            "CREATE UNIQUE INDEX core_listavigilancia_uuid_uniq ON core_listavigilancia (uuid);",
            reverse_sql="DROP INDEX IF EXISTS core_listavigilancia_uuid_uniq;",
        ),
        migrations.RunSQL(
            "CREATE UNIQUE INDEX core_parametromensual_uuid_uniq ON core_parametromensual (uuid);",
            reverse_sql="DROP INDEX IF EXISTS core_parametromensual_uuid_uniq;",
        ),
    ]
