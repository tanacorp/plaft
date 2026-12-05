from django.conf import settings
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.http import Http404
from django.urls import include, path

admin.site.site_header = "TANACASH - PLAFT – Administración"
admin.site.site_title = "TANACASH - PLAFT"


def admin_access(request, **kwargs):
    """Bloquea el admin en producción para no-superusuarios."""
    if not settings.DEBUG and not (request.user.is_authenticated and request.user.is_superuser):
        raise Http404
    from django.contrib.admin.sites import AdminSite
    return admin.site.index(request)


urlpatterns = [
    path("_sys/admin/", admin.site.urls),
    path("ingresar/", auth_views.LoginView.as_view(), name="login"),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("", include("core.urls")),
    path("clientes/", include("clientes.urls")),
    path("personal/", include("personal.urls")),
    path("operaciones/", include("operaciones.urls")),
    path("api/sync/", include("sync.urls")),
]
