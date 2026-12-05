from django.contrib import admin

from .models import Cliente, DeclaracionCliente, FamiliarPEP


class FamiliarInline(admin.TabularInline):
    model = FamiliarPEP
    extra = 0


class DeclaracionInline(admin.TabularInline):
    model = DeclaracionCliente
    extra = 0
    fields = ("tipo", "fecha_firma", "vigente_hasta", "archivo", "anulada")
    readonly_fields = ("vigente_hasta",)


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ("apellido_paterno", "nombres", "tipo_documento", "numero_documento", "regimen",
                    "condicion_pep", "bloqueado")
    list_filter = ("regimen", "condicion_pep", "es_residente", "bloqueado")
    search_fields = ("numero_documento", "apellido_paterno", "apellido_materno", "nombres")
    inlines = [FamiliarInline, DeclaracionInline]
    readonly_fields = ("regimen", "creado_por", "creado_en", "actualizado_en")

    def save_model(self, request, obj, form, change):
        if not obj.creado_por_id:
            obj.creado_por = request.user
        super().save_model(request, obj, form, change)


@admin.register(DeclaracionCliente)
class DeclaracionClienteAdmin(admin.ModelAdmin):
    list_display = ("cliente", "tipo", "fecha_firma", "vigente_hasta", "anulada")
    list_filter = ("tipo", "anulada")
    search_fields = ("cliente__numero_documento",)
    readonly_fields = ("vigente_hasta", "regimen_al_firmar", "sha256", "nombre_original", "subido_por")
