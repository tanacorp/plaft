from django.urls import path

from . import views

urlpatterns = [
    path("", views.lista, name="clientes"),
    path("nuevo/", views.editar, name="cliente_nuevo"),
    path("<int:pk>/", views.detalle, name="cliente_detalle"),
    path("<int:pk>/editar/", views.editar, name="cliente_editar"),
    path("<int:pk>/dj/subir/", views.subir_dj, name="cliente_subir_dj"),
    path("<int:pk>/anexo-iii/", views.anexo_iii_prellenado, name="cliente_anexo_iii"),
    path("<int:pk>/documento-identidad/", views.descargar_documento_identidad, name="cliente_documento_identidad"),
    path("<int:pk>/foto/", views.descargar_foto, name="cliente_foto"),
    path("<int:pk>/riesgo/", views.factores_riesgo, name="cliente_riesgo"),
    path("<int:pk>/aprobar/", views.aprobar_reforzado, name="cliente_aprobar"),
    path("dj/<int:pk>/descargar/", views.descargar_dj, name="cliente_dj_descargar"),
    path("dj/<int:pk>/anular/", views.anular_dj, name="cliente_dj_anular"),
]
