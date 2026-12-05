from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import BitacoraAcceso, Empresa, ListaVigilancia, ParametroMensual, PlantillaFormato, Sala, Usuario


@admin.register(Empresa)
class EmpresaAdmin(admin.ModelAdmin):
    list_display = ("razon_social", "ruc", "codigo_uif", "nombre_comercial", "activa")
    list_filter = ("activa",)
    search_fields = ("razon_social", "ruc", "codigo_uif")


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ("username", "first_name", "last_name", "rol", "sala", "codigo_interno", "is_active")
    list_filter = ("rol", "sala", "is_active")
    fieldsets = UserAdmin.fieldsets + (("PLAFT", {"fields": ("rol", "codigo_interno", "sala", "pin_autorizacion")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("PLAFT", {"fields": ("rol", "codigo_interno", "sala", "pin_autorizacion")}),)


@admin.register(Sala)
class SalaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "empresa", "departamento", "tipo", "numero_maquinas", "numero_mesas", "nivel_riesgo", "activa")
    list_filter = ("empresa", "tipo", "nivel_riesgo", "activa")


@admin.register(ParametroMensual)
class ParametroAdmin(admin.ModelAdmin):
    list_display = ("periodo", "tipo_cambio_promedio", "umbral_usd", "umbral_interno_pen", "registrado_por")
    readonly_fields = ("registrado_por",)

    def save_model(self, request, obj, form, change):
        if not obj.registrado_por_id:
            obj.registrado_por = request.user
        super().save_model(request, obj, form, change)


@admin.register(ListaVigilancia)
class ListaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "numero_documento", "tipo_lista", "activo")
    list_filter = ("tipo_lista", "activo")
    search_fields = ("nombre", "numero_documento")


@admin.register(PlantillaFormato)
class PlantillaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "tipo", "version", "vigente", "subido_en")


@admin.register(BitacoraAcceso)
class BitacoraAdmin(admin.ModelAdmin):
    list_display = ("fecha", "usuario", "metodo", "ruta", "estado_http", "ip")
    list_filter = ("metodo",)
    search_fields = ("ruta", "usuario__username")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
