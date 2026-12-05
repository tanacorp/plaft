"""Configuración del Sistema PLAFT – Corporación Gaming."""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

BASE_DIR = Path(__file__).resolve().parent.parent


def _cargar_env():
    """Carga variables de entorno desde .env.enc (cifrado) o .env (plano)."""
    enc_file = BASE_DIR / ".env.enc"
    key_file = BASE_DIR / "config.key"

    if enc_file.exists() and key_file.exists():
        try:
            from cryptography.fernet import Fernet
            from io import StringIO
            clave = key_file.read_bytes()
            contenido = Fernet(clave).decrypt(enc_file.read_bytes()).decode("utf-8")
            # Parsear manualmente las variables (sin escribir a disco)
            for linea in contenido.splitlines():
                linea = linea.strip()
                if not linea or linea.startswith("#") or "=" not in linea:
                    continue
                clave_var, _, valor = linea.partition("=")
                os.environ.setdefault(clave_var.strip(), valor.strip())
            return
        except Exception as exc:
            import warnings
            warnings.warn(f"PLAFT: no se pudo descifrar .env.enc: {exc}. Usando .env si existe.")

    # Fallback: .env en texto plano (desarrollo)
    if load_dotenv:
        load_dotenv(BASE_DIR / ".env")


_cargar_env()

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-insegura-cambiar")
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
RENDER_EXTERNAL_HOSTNAME = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)

CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()
]
if RENDER_EXTERNAL_HOSTNAME:
    render_origin = f"https://{RENDER_EXTERNAL_HOSTNAME}"
    if render_origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(render_origin)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "axes",
    "core",
    "clientes",
    "personal",
    "operaciones",
    "sync",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "axes.middleware.AxesMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.BitacoraAccesoMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.plaft",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# DB_ENGINE=sqlite  -> pruebas locales sin instalar nada (archivo db.sqlite3)
# DB_ENGINE=postgres -> producción (configure parámetros POSTGRES_ o DATABASE_URL en .env)
DB_ENGINE = os.getenv("DB_ENGINE", "sqlite").strip().lower()
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

if DB_ENGINE == "postgres" or DATABASE_URL.startswith(("postgres://", "postgresql://")):
    pg_options = {"connect_timeout": 5}
    sslmode = os.getenv("POSTGRES_SSLMODE")
    if sslmode:
        pg_options["sslmode"] = sslmode

    if DATABASE_URL:
        from urllib.parse import urlparse, unquote
        parsed = urlparse(DATABASE_URL)
        DATABASES = {
            "default": {
                "ENGINE": "django.db.backends.postgresql",
                "NAME": unquote(parsed.path.lstrip("/")),
                "USER": unquote(parsed.username or ""),
                "PASSWORD": unquote(parsed.password or ""),
                "HOST": parsed.hostname or "localhost",
                "PORT": str(parsed.port or 5432),
                "CONN_MAX_AGE": 60,
                "OPTIONS": pg_options,
            }
        }
    else:
        DATABASES = {
            "default": {
                "ENGINE": "django.db.backends.postgresql",
                "NAME": os.getenv("POSTGRES_DB", "plaft_gaming"),
                "USER": os.getenv("POSTGRES_USER", "plaft"),
                "PASSWORD": os.getenv("POSTGRES_PASSWORD", "plaft"),
                "HOST": os.getenv("POSTGRES_HOST", "localhost"),
                "PORT": os.getenv("POSTGRES_PORT", "5432"),
                "CONN_MAX_AGE": 60,
                "OPTIONS": pg_options,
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

AUTH_USER_MODEL = "core.Usuario"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es-pe"
TIME_ZONE = "America/Lima"
USE_I18N = True
USE_TZ = True
USE_THOUSAND_SEPARATOR = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

R2_BUCKET_NAME = os.getenv("R2_BUCKET_NAME", "").strip()
R2_ACCOUNT_ID = os.getenv("R2_ACCOUNT_ID", "").strip()
R2_ENDPOINT_URL = os.getenv("R2_ENDPOINT_URL", "").strip() or (
    f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com" if R2_ACCOUNT_ID else ""
)

if R2_BUCKET_NAME and R2_ENDPOINT_URL:
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "bucket_name": R2_BUCKET_NAME,
                "endpoint_url": R2_ENDPOINT_URL,
                "access_key": os.getenv("R2_ACCESS_KEY_ID", "").strip(),
                "secret_key": os.getenv("R2_SECRET_ACCESS_KEY", "").strip(),
                "region_name": os.getenv("R2_REGION", "auto").strip() or "auto",
                "signature_version": "s3v4",
                "default_acl": None,
                "querystring_auth": True,
                "file_overwrite": False,
            },
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
        },
    }
else:
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
        },
    }

# Los documentos PLAFT son reservados (Art. 42): no se sirven como estáticos,
# se descargan sólo a través de vistas con control de rol.
MEDIA_ROOT = Path(os.getenv("PLAFT_MEDIA_ROOT", BASE_DIR / "media"))
MEDIA_URL = "/no-publico/"
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
PLAFT_MAX_ARCHIVO_MB = 10
PLAFT_EXTENSIONES_PERMITIDAS = ["pdf", "jpg", "jpeg", "png"]

SESSION_COOKIE_AGE = 60 * 60 * 8
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_SSL_REDIRECT = True

# django-axes: bloqueo por intentos fallidos de login
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 1  # horas
AXES_LOCKOUT_PARAMETERS = ["username", "ip_address"]
AXES_RESET_ON_SUCCESS = True
AXES_VERBOSE = False

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

# Clave de cifrado para smtp_password (generar con: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
PLAFT_FERNET_KEY = os.getenv("PLAFT_FERNET_KEY", "")

# True solo si hay un proxy inverso de confianza (Nginx) que reenvía la IP real
PLAFT_TRUST_PROXY = os.getenv("PLAFT_TRUST_PROXY", "False").strip().lower() == "true"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

APP_NAME = os.getenv("APP_NAME", "TANACASH - PLAFT")
EMPRESA_NOMBRE = os.getenv("EMPRESA_NOMBRE", "CORPORACIÓN GAMING S.A.C.")
MANUAL_VERSION = os.getenv("MANUAL_VERSION", "3.0")

# NODO=SALA   -> instancia local en sala (SQLite, sync nocturna hacia el servidor)
# NODO=SERVER -> servidor central (PostgreSQL, recibe sync de todas las salas)
NODO = os.getenv("PLAFT_NODO", "SALA").strip().upper()
IS_SERVER = NODO == "SERVER"
IS_SALA = NODO == "SALA"

# URL y credencial del servidor central (solo se usa cuando NODO=SALA)
SYNC_SERVER_URL = os.getenv("PLAFT_SYNC_URL", "").strip().rstrip("/")
SYNC_API_KEY = os.getenv("PLAFT_SYNC_KEY", "").strip()

LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "detallado": {"format": "{asctime} {levelname} {name} {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "detallado"},
        "archivo": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": LOG_DIR / "plaft.log",
            "maxBytes": 10 * 1024 * 1024,
            "backupCount": 5,
            "formatter": "detallado",
            "encoding": "utf-8",
        },
    },
    "loggers": {
        "plaft": {"handlers": ["console", "archivo"], "level": "INFO", "propagate": False},
        "axes": {"handlers": ["console", "archivo"], "level": "WARNING", "propagate": False},
    },
}
