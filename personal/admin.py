from django.contrib import admin

from .models import Colaborador, DeclaracionPersonal, EstudioColaborador, ExperienciaColaborador


class EstudioInline(admin.TabularInline):
    model = EstudioColaborador
    extra = 0


class ExperienciaInline(admin.TabularInline):
    model = ExperienciaColaborador
    extra = 0


@admin.register(Colaborador)
class ColaboradorAdmin(admin.ModelAdmin):
    list_display = ("apellidos", "nombres", "cargo", "tipo", "comprendido", "fecha_ingreso", "fecha_cese")
    list_filter = ("tipo", "comprendido", "puesto_sensible")
    search_fields = ("apellidos", "nombres", "numero_documento")
    inlines = [EstudioInline, ExperienciaInline]


@admin.register(DeclaracionPersonal)
class DeclaracionPersonalAdmin(admin.ModelAdmin):
    list_display = ("colaborador", "tipo", "fecha_firma", "vigente_hasta", "version_manual", "anulada")
    list_filter = ("tipo", "version_manual", "anulada")
    readonly_fields = ("vigente_hasta", "sha256", "nombre_original", "subido_por")
