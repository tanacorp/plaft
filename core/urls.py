from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("formatos/", views.centro_formatos, name="formatos"),
    path("formatos/descargar/<slug:codigo>/", views.descargar_formato, name="descargar_formato"),
    path("formatos/plantillas/subir/", views.plantilla_subir, name="plantilla_subir"),
    path("formatos/plantillas/<int:pk>/", views.plantilla_descargar, name="plantilla_descargar"),
    path("parametros/", views.parametros, name="parametros"),
    path("parametros/<int:pk>/editar/", views.parametro_editar, name="parametro_editar"),
    path("parametros/<int:pk>/eliminar/", views.parametro_eliminar, name="parametro_eliminar"),
    path("salas/", views.salas, name="salas"),
    path("salas/nueva/", views.sala_editar, name="sala_nueva"),
    path("salas/<int:pk>/", views.sala_editar, name="sala_editar"),
    path("empresas/nueva/", views.empresa_editar, name="empresa_nueva"),
    path("empresas/<int:pk>/", views.empresa_editar, name="empresa_editar"),
    path("usuarios/", views.usuarios_lista, name="usuarios"),
    path("usuarios/nuevo/", views.usuario_crear, name="usuario_crear"),
    path("usuarios/<int:pk>/", views.usuario_editar, name="usuario_editar"),
    path("usuarios/<int:pk>/toggle/", views.usuario_toggle, name="usuario_toggle"),
    path("configuracion/", views.configuracion_sistema, name="configuracion"),
    path("configuracion/respaldo/", views.descargar_respaldo_sistema, name="descargar_respaldo"),
    path("informe-anual/", views.informe_anual_iaoc_descargar, name="informe_anual"),
    path("listas/", views.listas, name="listas"),
    path("listas/ejecutar-cruce/", views.ejecutar_cruce_web, name="ejecutar_cruce_listas"),
    path("bitacora/", views.bitacora_accesos, name="bitacora"),
]
