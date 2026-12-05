"""Utilidades para los documentos escaneados (declaraciones juradas, actas, sustentos)."""
import hashlib
import os
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

FIRMAS_ARCHIVO = {
    "pdf": [b"%PDF"],
    "png": [b"\x89PNG"],
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
}


def validar_archivo(archivo):
    """Extensión permitida, tamaño máximo y firma real del archivo (no sólo la extensión)."""
    nombre = getattr(archivo, "name", "") or ""
    ext = nombre.rsplit(".", 1)[-1].lower() if "." in nombre else ""
    permitidas = settings.PLAFT_EXTENSIONES_PERMITIDAS
    if ext not in permitidas:
        raise ValidationError(f"Formato no permitido. Use: {', '.join(permitidas).upper()}.")
    max_bytes = settings.PLAFT_MAX_ARCHIVO_MB * 1024 * 1024
    if archivo.size > max_bytes:
        raise ValidationError(f"El archivo supera {settings.PLAFT_MAX_ARCHIVO_MB} MB.")
    try:
        posicion = archivo.tell()
        archivo.seek(0)
        cabecera = archivo.read(8)
        archivo.seek(posicion)
    except (AttributeError, OSError):
        return
    if not any(cabecera.startswith(f) for f in FIRMAS_ARCHIVO.get(ext, [])):
        raise ValidationError("El contenido del archivo no corresponde a su extensión.")


def calcular_sha256(archivo) -> str:
    h = hashlib.sha256()
    archivo.seek(0)
    for bloque in iter(lambda: archivo.read(65536), b""):
        h.update(bloque)
    archivo.seek(0)
    return h.hexdigest()


def _ruta(carpeta: str, nombre_original: str) -> str:
    """Guarda con nombre aleatorio para no exponer datos del titular en el nombre del archivo."""
    ext = os.path.splitext(nombre_original)[1].lower()
    hoy = timezone.localdate()
    return f"{carpeta}/{hoy:%Y/%m}/{uuid.uuid4().hex}{ext}"


# Funciones explícitas a nivel de módulo: las migraciones de Django deben poder importarlas.
def ruta_dj_cliente(instancia, nombre):
    return _ruta("dj/clientes", nombre)


def ruta_dj_personal(instancia, nombre):
    return _ruta("dj/personal", nombre)


def ruta_plantilla(instancia, nombre):
    return _ruta("plantillas", nombre)


def ruta_sustento_operacion(instancia, nombre):
    return _ruta("ro/sustentos", nombre)


def ruta_evidencia_inusual(instancia, nombre):
    return _ruta("inusuales/evidencias", nombre)
