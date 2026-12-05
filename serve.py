"""Servidor de producción para Windows usando Waitress.

Uso:
    python serve.py                  # puerto 8080 por defecto
    python serve.py --port 80        # puerto personalizado
    python serve.py --host 0.0.0.0   # escuchar en todas las interfaces
"""
import argparse
import os
import sys
from pathlib import Path

# Cargar .env antes de importar Django
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except ImportError:
    pass

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django
django.setup()

from django.conf import settings
from django.contrib.staticfiles.handlers import StaticFilesHandler
from waitress import serve
from config.wsgi import application


def main():
    parser = argparse.ArgumentParser(description="Servidor PLAFT (Waitress)")
    parser.add_argument("--host", default=os.getenv("PLAFT_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT") or os.getenv("PLAFT_PORT", "8080")))
    parser.add_argument("--threads", type=int, default=int(os.getenv("PLAFT_THREADS", "4")))
    args = parser.parse_args()

    # En DEBUG sirve estáticos desde Waitress; en producción debe hacerlo IIS/Nginx
    app = StaticFilesHandler(application) if settings.DEBUG else application

    print(f"Sistema PLAFT iniciado en http://{args.host}:{args.port}")
    print(f"Threads: {args.threads} | DEBUG: {settings.DEBUG}")
    print("Presione Ctrl+C para detener.")

    serve(app, host=args.host, port=args.port, threads=args.threads,
          channel_timeout=120, cleanup_interval=30)


if __name__ == "__main__":
    main()
