"""
Herramienta de cifrado del archivo de configuración .env

Uso:
    python cifrar_config.py cifrar    -> lee .env, genera .env.enc y config.key
    python cifrar_config.py descifrar -> lee .env.enc + config.key, muestra el contenido
    python cifrar_config.py verificar -> comprueba que .env.enc se puede descifrar correctamente

En producción (NODO=SALA):
    1. Configure el .env con todos los valores correctos
    2. Ejecute:  python cifrar_config.py cifrar
    3. Elimine el .env:  del .env
    4. Guarde config.key en un lugar seguro (USB, gestor de contraseñas)
    5. El sistema arrancará leyendo .env.enc automáticamente

IMPORTANTE:
    - config.key es la llave maestra. Sin ella no se puede descifrar .env.enc.
    - Haga una copia de config.key fuera del servidor.
    - Nunca suba config.key ni .env.enc al repositorio de código.
"""
import sys
from pathlib import Path

# El script vive en tools/ pero los archivos .env están en la raíz del proyecto
BASE_DIR = Path(__file__).parent.parent
ENV_FILE = BASE_DIR / ".env"
ENC_FILE = BASE_DIR / ".env.enc"
KEY_FILE = BASE_DIR / "config.key"


def _get_fernet(key_bytes: bytes):
    from cryptography.fernet import Fernet
    return Fernet(key_bytes)


def cmd_cifrar():
    if not ENV_FILE.exists():
        print(f"[ERROR] No se encontró {ENV_FILE}")
        sys.exit(1)

    from cryptography.fernet import Fernet
    clave = Fernet.generate_key()
    f = _get_fernet(clave)

    contenido = ENV_FILE.read_bytes()
    cifrado = f.encrypt(contenido)

    ENC_FILE.write_bytes(cifrado)
    KEY_FILE.write_bytes(clave)

    # Restringir permisos del archivo de clave en Windows
    try:
        import subprocess
        subprocess.run(
            ["icacls", str(KEY_FILE), "/inheritance:r",
             "/grant:r", f"{_usuario_actual()}:(R)"],
            check=True, capture_output=True
        )
    except Exception:
        pass  # En Linux/Mac usar chmod 600

    print(f"[OK] Configuración cifrada en: {ENC_FILE}")
    print(f"[OK] Clave maestra guardada en: {KEY_FILE}")
    print()
    print("PRÓXIMOS PASOS:")
    print(f"  1. Haga una copia de seguridad de {KEY_FILE} fuera del servidor")
    print(f"  2. Elimine el .env original:  del .env")
    print(f"  3. El sistema usará .env.enc automáticamente al arrancar")
    print()
    print("[AVISO] Sin config.key no podrá recuperar la configuración.")


def cmd_descifrar():
    if not ENC_FILE.exists():
        print(f"[ERROR] No se encontró {ENC_FILE}")
        sys.exit(1)
    if not KEY_FILE.exists():
        print(f"[ERROR] No se encontró {KEY_FILE}")
        sys.exit(1)

    clave = KEY_FILE.read_bytes()
    f = _get_fernet(clave)
    try:
        contenido = f.decrypt(ENC_FILE.read_bytes()).decode("utf-8")
        print("=== Contenido descifrado de .env.enc ===")
        print(contenido)
    except Exception as e:
        print(f"[ERROR] No se pudo descifrar: {e}")
        sys.exit(1)


def cmd_verificar():
    if not ENC_FILE.exists():
        print(f"[ERROR] No se encontró {ENC_FILE}")
        sys.exit(1)
    if not KEY_FILE.exists():
        print(f"[ERROR] No se encontró {KEY_FILE}")
        sys.exit(1)

    clave = KEY_FILE.read_bytes()
    f = _get_fernet(clave)
    try:
        contenido = f.decrypt(ENC_FILE.read_bytes()).decode("utf-8")
        lineas = [l for l in contenido.splitlines() if l.strip() and not l.startswith("#")]
        print(f"[OK] .env.enc es válido — {len(lineas)} variables configuradas")
        for linea in lineas:
            clave_var = linea.split("=")[0]
            print(f"     {clave_var}=***")
    except Exception as e:
        print(f"[ERROR] .env.enc está corrupto o config.key no corresponde: {e}")
        sys.exit(1)


def _usuario_actual() -> str:
    try:
        import os
        return os.environ.get("USERNAME", os.environ.get("USER", ""))
    except Exception:
        return ""


COMANDOS = {"cifrar": cmd_cifrar, "descifrar": cmd_descifrar, "verificar": cmd_verificar}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMANDOS:
        print(__doc__)
        print(f"Comandos disponibles: {', '.join(COMANDOS)}")
        sys.exit(1)
    COMANDOS[sys.argv[1]]()
