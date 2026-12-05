"""
Servicio Windows para PLAFT.

Uso desde la raiz del proyecto, como Administrador:
    python tools\\plaft_servicio.py install
    python tools\\plaft_servicio.py start
    python tools\\plaft_servicio.py stop
    python tools\\plaft_servicio.py remove
    python tools\\plaft_servicio.py status
    python tools\\plaft_servicio.py debug
"""
import os
import sys
import subprocess
import threading
from pathlib import Path

BASE_DIR   = Path(__file__).resolve().parent.parent
VENV_DIR   = BASE_DIR / ".venv"
PYTHONW    = VENV_DIR / "Scripts" / "pythonw.exe"
SCRIPT     = Path(__file__).resolve()
LOG_DIR    = BASE_DIR / "logs"

NOMBRE  = "PLAFT"
DISPLAY = "Sistema PLAFT - Corporacion Gaming"
DESC    = "Prevencion de LA/FT y FP (Res. SBS N 01015-2026)"

# Asegurar que el venv y el proyecto estén en sys.path cuando
# este script es invocado por pythonservice.exe o pythonw.exe
for _p in [
    str(BASE_DIR),
    str(VENV_DIR / "Lib" / "site-packages"),
]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

os.chdir(BASE_DIR)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


# ---------------------------------------------------------------------------
# Modo servicio SCM  (invocado por pythonw.exe cuando Windows inicia el svc)
# ---------------------------------------------------------------------------
def _modo_servicio():
    import win32service
    import win32serviceutil
    import win32event
    import servicemanager

    class _Svc(win32serviceutil.ServiceFramework):
        _svc_name_         = NOMBRE
        _svc_display_name_ = DISPLAY
        _svc_description_  = DESC

        def __init__(self, args):
            win32serviceutil.ServiceFramework.__init__(self, args)
            self._stop = win32event.CreateEvent(None, 0, 0, None)
            self._srv  = None

        def SvcStop(self):
            self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
            if self._srv:
                try:
                    self._srv.close()
                except Exception:
                    pass
            win32event.SetEvent(self._stop)

        def SvcDoRun(self):
            # Reportar RUNNING antes de cualquier inicialización
            self.ReportServiceStatus(win32service.SERVICE_RUNNING)
            servicemanager.LogMsg(
                servicemanager.EVENTLOG_INFORMATION_TYPE,
                servicemanager.PYS_SERVICE_STARTED,
                (NOMBRE, ""),
            )
            threading.Thread(target=self._run, daemon=True).start()
            win32event.WaitForSingleObject(self._stop, win32event.INFINITE)

        def _run(self):
            try:
                import django
                django.setup()
                from waitress import create_server
                from config.wsgi import application
                host    = os.getenv("PLAFT_HOST", "0.0.0.0")
                port    = int(os.getenv("PLAFT_PORT", "8080"))
                threads = int(os.getenv("PLAFT_THREADS", "4"))
                self._srv = create_server(
                    application, host=host, port=port, threads=threads,
                    channel_timeout=120, cleanup_interval=30,
                )
                self._srv.run()
            except Exception as e:
                servicemanager.LogErrorMsg(f"PLAFT error: {e}")
                win32event.SetEvent(self._stop)

    servicemanager.Initialize()
    servicemanager.PrepareToHostSingle(_Svc)
    servicemanager.StartServiceCtrlDispatcher()


# ---------------------------------------------------------------------------
# Comandos de gestión (invocados manualmente desde consola de Admin)
# ---------------------------------------------------------------------------
def _sc(*args):
    r = subprocess.run(["sc"] + list(args), capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    if out:
        print(out)
    return r.returncode


def cmd_install():
    import winreg
    LOG_DIR.mkdir(exist_ok=True)
    if not PYTHONW.exists():
        print(f"[ERROR] No se encontro: {PYTHONW}")
        sys.exit(1)

    # Eliminar servicio anterior
    _sc("stop", NOMBRE)
    _sc("delete", NOMBRE)

    # 1. Crear el servicio con un binPath temporal simple (sin espacios)
    #    sc.exe siempre agrega un espacio al inicio del valor — lo corregimos
    #    despues via winreg escribiendo ImagePath directamente.
    tmp_exe = str(PYTHONW).replace(" ", "??")  # placeholder sin espacios
    r = subprocess.run(
        ["sc", "create", NOMBRE,
         f"binPath={tmp_exe}",
         "start=", "auto",
         f"DisplayName= {DISPLAY}"],
        capture_output=True, text=True
    )
    out = (r.stdout + r.stderr).strip()
    if out:
        print(out)
    if r.returncode != 0:
        print("[ERROR] No se pudo crear el servicio.")
        sys.exit(1)

    # 2. Corregir ImagePath en el registro directamente (sin el espacio de sc.exe)
    image_path = f'"{PYTHONW}" "{SCRIPT}" --service'
    reg_key = f"SYSTEM\\CurrentControlSet\\Services\\{NOMBRE}"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_key,
                            0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "ImagePath", 0, winreg.REG_EXPAND_SZ, image_path)
        print(f"[OK] ImagePath registrado: {image_path}")
    except PermissionError:
        print("[ERROR] Sin permisos para escribir en el registro. Ejecute como Administrador.")
        _sc("delete", NOMBRE)
        sys.exit(1)

    _sc("description", NOMBRE, DESC)
    _sc("failure", NOMBRE,
        "reset=", "60",
        "actions=", "restart/5000/restart/10000/restart/30000")
    print(f"[OK] Servicio '{NOMBRE}' registrado.")


def cmd_start():
    rc = _sc("start", NOMBRE)
    if rc != 0:
        print(f"[AVISO] sc start retorno {rc} — verificando estado...")
    import time; time.sleep(3)
    _sc("query", NOMBRE)


def cmd_stop():
    _sc("stop", NOMBRE)


def cmd_remove():
    _sc("stop", NOMBRE)
    rc = _sc("delete", NOMBRE)
    if rc == 0:
        print(f"[OK] Servicio '{NOMBRE}' eliminado.")


def cmd_status():
    _sc("query", NOMBRE)


def cmd_debug():
    import django
    django.setup()
    from waitress import serve
    from config.wsgi import application
    host    = os.getenv("PLAFT_HOST", "0.0.0.0")
    port    = int(os.getenv("PLAFT_PORT", "8080"))
    threads = int(os.getenv("PLAFT_THREADS", "4"))
    print(f"[DEBUG] PLAFT en http://{host}:{port}  (Ctrl+C para detener)")
    serve(application, host=host, port=port, threads=threads)


COMANDOS = {
    "install": cmd_install,
    "start":   cmd_start,
    "stop":    cmd_stop,
    "remove":  cmd_remove,
    "status":  cmd_status,
    "debug":   cmd_debug,
}

if __name__ == "__main__":
    # Invocado por Windows SCM via pythonw.exe con --service
    if "--service" in sys.argv:
        _modo_servicio()
        sys.exit(0)

    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd not in COMANDOS:
        print("Uso: python tools\\plaft_servicio.py "
              "[install | start | stop | remove | status | debug]")
        sys.exit(1)

    COMANDOS[cmd]()
