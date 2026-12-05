"""Muestra qué base de datos usará Django y por qué. Lo ejecuta iniciar.bat en el paso 5."""
import os
import pathlib
import sys

BASE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

archivo = BASE / "config" / "settings.py"

BLOQUE_NUEVO = '''# DB_ENGINE=sqlite  -> pruebas locales sin instalar nada (archivo db.sqlite3)
# DB_ENGINE=postgres -> produccion (descomente los parametros POSTGRES_ en .env)
DB_ENGINE = os.getenv("DB_ENGINE", "sqlite").strip().lower()

if DB_ENGINE == "postgres":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("POSTGRES_DB", "plaft_gaming"),
            "USER": os.getenv("POSTGRES_USER", "plaft"),
            "PASSWORD": os.getenv("POSTGRES_PASSWORD", "plaft"),
            "HOST": os.getenv("POSTGRES_HOST", "localhost"),
            "PORT": os.getenv("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
            "OPTIONS": {"connect_timeout": 5},
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.getenv("SQLITE_PATH", BASE_DIR / "db.sqlite3"),
            "OPTIONS": {"timeout": 20},
        }
    }
'''


def reparar_settings():
    """Reemplaza el bloque DATABASES antiguo (solo PostgreSQL) por el que admite SQLite."""
    import re
    import shutil
    texto = archivo.read_text(encoding="utf-8-sig", errors="replace")
    if "DB_ENGINE" in texto:
        return False
    patron = re.compile(r"^DATABASES = \{\n.*?^\}[ \t]*\n", re.S | re.M)
    if not patron.search(texto):
        return False
    shutil.copy2(archivo, archivo.with_name("settings.py.bak"))
    archivo.write_text(patron.sub(lambda _m: BLOQUE_NUEVO, texto, count=1), encoding="utf-8")
    for pyc in (archivo.parent / "__pycache__").glob("settings*.pyc"):
        pyc.unlink(missing_ok=True)
    return True


if reparar_settings():
    print("      settings.py actualizado automaticamente (respaldo: config\\settings.py.bak)")

crudo = archivo.read_bytes()
texto = crudo.decode("utf-8", errors="replace")
env = BASE / ".env"
env_txt = env.read_text(encoding="utf-8", errors="replace") if env.exists() else ""
pide_postgres = any(linea.strip().lower().startswith("db_engine=postgres") for linea in env_txt.splitlines())

print("      Archivo settings :", archivo)
print("      Contiene DB_ENGINE:", "si" if "DB_ENGINE" in texto else "NO")
print("      Bloques DATABASES:", texto.count("DATABASES = {"))
if crudo[:2] in (b"\xff\xfe", b"\xfe\xff"):
    print("      [!] settings.py esta guardado en UTF-16: guardelo como UTF-8")
print("      .env pide PostgreSQL:", "si" if pide_postgres else "no (SQLite)")
if os.environ.get("DB_ENGINE"):
    print("      Variable de Windows DB_ENGINE =", os.environ["DB_ENGINE"])

try:
    import django
    django.setup()
    from django.conf import settings
except Exception as exc:  # noqa: BLE001
    print("[ERROR] Django no pudo cargar settings.py:", exc)
    sys.exit(1)

motor = settings.DATABASES["default"]["ENGINE"].split(".")[-1]
print("      Motor en uso     :", motor, "|", settings.DATABASES["default"]["NAME"])

if motor == "postgresql" and not pide_postgres:
    print()
    print("[ERROR] Django sigue usando PostgreSQL aunque .env no lo pide. Causa probable:")
    if "DB_ENGINE" not in texto:
        print("  - El archivo de arriba NO tiene el codigo nuevo: se edito otro archivo o no se guardo.")
    elif texto.count("DATABASES = {") > 2:
        print("  - Quedo el bloque DATABASES antiguo ademas del nuevo: borre el bloque viejo")
        print("    (el que solo tiene django.db.backends.postgresql, fuera del if/else).")
    elif os.environ.get("DB_ENGINE", "").lower() == "postgres":
        print("  - Existe una variable de entorno de Windows DB_ENGINE=postgres: eliminela.")
    else:
        print("  - Revise que el bloque pegado conserve los espacios de indentacion.")
    sys.exit(4)
sys.exit(0)
