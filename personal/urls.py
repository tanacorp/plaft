from django.urls import path

from . import views

urlpatterns = [
    path("", views.lista, name="personal"),
    path("nuevo/", views.editar, name="colaborador_nuevo"),
    path("<int:pk>/", views.detalle, name="colaborador_detalle"),
    path("<int:pk>/editar/", views.editar, name="colaborador_editar"),
    path("<int:pk>/dj/subir/", views.subir_dj, name="colaborador_subir_dj"),
    path("<int:pk>/anexo-iv/", views.anexo_iv_prellenado, name="colaborador_anexo_iv"),
    path("<int:pk>/anexo-v/", views.anexo_v_prellenado, name="colaborador_anexo_v"),
    path("dj/<int:pk>/descargar/", views.descargar_dj, name="colaborador_dj_descargar"),
    path("capacitaciones/", views.capacitaciones_lista, name="capacitaciones"),
    path("capacitaciones/nueva/", views.capacitacion_crear, name="capacitacion_nueva"),
    path("capacitaciones/<int:pk>/", views.capacitacion_detalle, name="capacitacion_detalle"),
    path("capacitaciones/<int:pk>/archivo/<str:campo>/", views.capacitacion_archivo, name="capacitacion_archivo"),
]
