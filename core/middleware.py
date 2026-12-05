from django.conf import settings

from .models import BitacoraAcceso

RUTAS_EXCLUIDAS = ("/static/", "/favicon.ico", "/admin/jsi18n/")


class BitacoraAccesoMiddleware:
    """Registra cada acceso autenticado (Art. 35.4)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        usuario = getattr(request, "user", None)
        if usuario is not None and usuario.is_authenticated and not request.path.startswith(RUTAS_EXCLUIDAS):
            # Usar REMOTE_ADDR como fuente confiable; X-Forwarded-For solo si hay proxy de confianza configurado
            ip = request.META.get("REMOTE_ADDR")
            forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "").strip()
            if forwarded and getattr(settings, "PLAFT_TRUST_PROXY", False):
                ip = forwarded.split(",")[0].strip() or ip
            try:
                BitacoraAcceso.objects.create(usuario=usuario, metodo=request.method[:8],
                                              ruta=request.get_full_path()[:300],
                                              estado_http=response.status_code, ip=ip or None)
            except Exception:  # la bitácora nunca debe tumbar la operación de caja
                pass
        return response
