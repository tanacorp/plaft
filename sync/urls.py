from django.urls import path
from . import views

urlpatterns = [
    path("pull/", views.pull, name="sync_pull"),
    path("push/", views.push, name="sync_push"),
    path("estado/", views.estado, name="sync_estado"),
]
