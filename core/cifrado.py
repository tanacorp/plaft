"""Cifrado simétrico Fernet para campos sensibles en BD (ej. smtp_password)."""
import logging

from django.conf import settings

log = logging.getLogger("plaft")

_fernet = None


def _get_fernet():
    global _fernet
    if _fernet is not None:
        return _fernet
    key = getattr(settings, "PLAFT_FERNET_KEY", "").strip()
    if not key:
        return None
    try:
        from cryptography.fernet import Fernet
        _fernet = Fernet(key.encode() if isinstance(key, str) else key)
        return _fernet
    except Exception as exc:
        log.warning("PLAFT_FERNET_KEY inválida, smtp_password no se cifrará: %s", exc)
        return None


def cifrar(valor: str) -> str:
    """Cifra un string. Si no hay clave configurada devuelve el valor sin cifrar."""
    if not valor:
        return valor
    f = _get_fernet()
    if f is None:
        return valor
    return f.encrypt(valor.encode()).decode()


def descifrar(valor: str) -> str:
    """Descifra un string. Si falla (valor en texto plano antiguo) lo devuelve tal cual."""
    if not valor:
        return valor
    f = _get_fernet()
    if f is None:
        return valor
    try:
        return f.decrypt(valor.encode()).decode()
    except Exception:
        # Valor guardado antes de activar el cifrado: devolver en texto plano
        return valor
