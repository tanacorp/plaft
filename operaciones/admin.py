from django.contrib import admin

from .models import Alerta, EnvioRO, Operacion, OperacionInusual


@admin.register(Operacion)
class OperacionAdmin(admin.ModelAdmin):
    """El RO no se crea ni se borra desde el admin: Art. 26.1.b prohíbe omitir o alterar el RO."""
    list_display = ("correlativo", "fecha_hora", "sala", "cliente_nombre", "tipo", "monto_pen", "estado",
                    "supera_umbral_normativo")
    list_filter = ("tipo", "estado", "sala", "supera_umbral_normativo")
    search_fields = ("correlativo", "cliente_numero_documento", "cliente_nombre")
    date_hierarchy = "fecha_hora"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]


@admin.register(Alerta)
class AlertaAdmin(admin.ModelAdmin):
    list_display = ("creada_en", "tipo", "criticidad", "cliente", "estado")
    list_filter = ("tipo", "criticidad", "estado")


@admin.register(OperacionInusual)
class InusualAdmin(admin.ModelAdmin):
    list_display = ("codigo", "fecha_hora_deteccion", "sala", "conclusion", "numero_ros")
    list_filter = ("conclusion", "sala")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EnvioRO)
class EnvioAdmin(admin.ModelAdmin):
    list_display = ("desde", "hasta", "destinatario", "numero_registros", "enviado_en")
