"""
Art. 29.4: cruce de la base de clientes, trabajadores y proveedores contra las
listas cada vez que se actualizan y como mínimo una vez por semana.
Programar con cron:  0 6 * * 1  python manage.py cruzar_listas
"""
from django.core.management.base import BaseCommand
from core.models import ejecutar_cruce_listas_total


class Command(BaseCommand):
    help = "Cruza clientes y colaboradores contra las listas de vigilancia activas."

    def handle(self, *args, **opts):
        n_cli, n_per = ejecutar_cruce_listas_total()
        self.stdout.write(self.style.SUCCESS(
            f"Cruce terminado (Art. 29.4). Alertas generadas en clientes: {n_cli}, hallazgos en colaboradores: {n_per}."
        ))
