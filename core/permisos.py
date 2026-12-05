from functools import wraps
from pathlib import Path

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404

from .models import Rol

# Quién puede hacer qué (Art. 53 y reserva del Art. 42)
CAJA = (Rol.CAJERO, Rol.SUPERVISOR, Rol.ADMINISTRADOR, Rol.OFICIAL, Rol.GERENCIA)
SUPERVISION = (Rol.SUPERVISOR, Rol.ADMINISTRADOR, Rol.OFICIAL, Rol.GERENCIA)
CUMPLIMIENTO = (Rol.OFICIAL, Rol.ADMINISTRADOR)
CONSULTA_CUMPLIMIENTO = (Rol.OFICIAL, Rol.ADMINISTRADOR, Rol.AUDITOR)
PERSONAL = (Rol.RRHH, Rol.ADMINISTRADOR, Rol.OFICIAL)
GERENCIA = (Rol.GERENCIA,)


def rol_requerido(*roles):
    def decorador(vista):
        @login_required
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.tiene_rol(*roles):
                raise PermissionDenied("Su rol no tiene acceso a esta opción.")
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador


def servir_archivo(campo_archivo, nombre_descarga: str):
    """Entrega un archivo privado como descarga; nunca desde una URL pública."""
    if not campo_archivo:
        raise Http404("Sin archivo.")
    try:
        manejador = campo_archivo.open("rb")
    except FileNotFoundError:
        raise Http404("El archivo no se encuentra en el almacenamiento.") from None
    ext = Path(campo_archivo.name).suffix
    if not nombre_descarga.lower().endswith(ext.lower()):
        nombre_descarga += ext
    return FileResponse(manejador, as_attachment=True, filename=nombre_descarga)
