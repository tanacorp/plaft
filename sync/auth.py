import json
import functools

from django.conf import settings
from django.http import JsonResponse

from .models import SalaSync


def _json_body(request) -> dict:
    try:
        return json.loads(request.body)
    except Exception:
        return {}


def api_key_requerida(vista):
    """Decorator: valida X-PLAFT-Key y que el nodo sea SERVER."""
    @functools.wraps(vista)
    def wrapper(request, *args, **kwargs):
        if not settings.IS_SERVER:
            return JsonResponse({"error": "Este nodo no es el servidor central."}, status=403)
        key = request.headers.get("X-PLAFT-Key", "").strip()
        if not key:
            return JsonResponse({"error": "API key requerida."}, status=401)
        try:
            sala_sync = SalaSync.objects.select_related("sala").get(api_key=key, activa=True)
        except SalaSync.DoesNotExist:
            return JsonResponse({"error": "API key inválida o sala inactiva."}, status=403)
        request.sala_sync = sala_sync
        return vista(request, *args, **kwargs)
    return wrapper
