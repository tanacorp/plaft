from django.conf import settings


def plaft(request):
    empresa_nombre = settings.EMPRESA_NOMBRE
    usuario = getattr(request, "user", None)
    if usuario and usuario.is_authenticated and hasattr(usuario, "sala") and usuario.sala and usuario.sala.empresa:
        empresa_nombre = usuario.sala.empresa.razon_social

    ctx = {
        "APP_NAME": getattr(settings, "APP_NAME", "TANACASH - PLAFT"),
        "EMPRESA_NOMBRE": empresa_nombre,
        "MANUAL_VERSION": settings.MANUAL_VERSION,
    }
    if usuario and usuario.is_authenticated and usuario.tiene_rol("OFICIAL", "ADMINISTRADOR", "SUPERVISOR"):
        from operaciones.models import Alerta, EstadoOperacion, Operacion
        pendientes_qs = Operacion.objects.filter(
            estado__in=[EstadoOperacion.PENDIENTE, EstadoOperacion.BLOQUEADA])
        if usuario.rol in ("CAJERO", "SUPERVISOR") and usuario.sala_id and not usuario.is_superuser:
            pendientes_qs = pendientes_qs.filter(sala_id=usuario.sala_id)
        ctx["badge_pendientes"] = pendientes_qs.count()
        if usuario.tiene_rol("OFICIAL", "ADMINISTRADOR"):
            ctx["badge_alertas"] = Alerta.objects.filter(estado="NUEVA").count()
    return ctx
