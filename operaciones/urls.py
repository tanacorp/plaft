from django.urls import path

from . import views

urlpatterns = [
    path("", views.lista, name="operaciones"),
    path("nueva/", views.nueva, name="operacion_nueva"),
    path("contingencia/", views.contingencia_terminal, name="operaciones_contingencia"),
    path("contingencia/importar/", views.importar_contingencia, name="operaciones_importar_contingencia"),
    path("api/sincronizar-contingencia/", views.api_sincronizar_contingencia, name="api_sincronizar_contingencia"),
    path("<int:pk>/", views.detalle, name="operacion_detalle"),
    path("<int:pk>/aprobar/", views.aprobar, name="operacion_aprobar"),
    path("<int:pk>/aprobar-token/", views.aprobar_con_token, name="operacion_aprobar_token"),
    path("<int:pk>/rechazar/", views.rechazar, name="operacion_rechazar"),
    path("<int:pk>/listas/", views.resolver_csnu, name="operacion_resolver_csnu"),
    path("<int:pk>/anexo-iii/", views.anexo_iii_operacion, name="operacion_anexo_iii"),
    path("<int:pk>/acta-premio/", views.operacion_acta_premio, name="operacion_acta_premio"),
    path("<int:pk>/subir-acta/", views.operacion_subir_acta, name="operacion_subir_acta"),
    path("<int:pk>/archivo/<str:campo>/", views.descargar_acta, name="operacion_archivo"),
    path("exportar/", views.exportar, name="operaciones_exportar"),
    path("envios/", views.envios, name="envios"),
    path("envios/<int:pk>/excel/", views.envio_excel, name="envio_excel"),
    path("envios/<int:pk>/constancia/", views.envio_constancia, name="envio_constancia"),
    path("alertas/", views.alertas, name="alertas"),
    path("inusuales/", views.inusuales, name="inusuales"),
    path("inusuales/reportar/", views.inusual_nueva, name="inusual_nueva"),
    path("inusuales/<int:pk>/", views.inusual_detalle, name="inusual_detalle"),
    path("inusuales/<int:pk>/anexo-viii/", views.inusual_anexo_viii, name="inusual_anexo_viii"),
    path("inusuales/<int:pk>/expediente-ros/", views.inusual_expediente_ros, name="inusual_expediente_ros"),
    path("inusuales/<int:pk>/constancia-ros/", views.inusual_constancia_ros, name="inusual_constancia_ros"),
    path("inusuales/<int:pk>/evidencia/", views.inusual_evidencia, name="inusual_evidencia"),
]
