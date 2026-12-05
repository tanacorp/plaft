# Guía de Despliegue — Sistema PLAFT

Arquitectura de sincronización nocturna entre salas y servidor central.

```
[Sala 1..N — Windows — SQLite]
  Cajero y Supervisor operan offline
  Cron 11 PM → sincroniza con servidor
        │
        │  HTTPS  POST /api/sync/push/
        │         GET  /api/sync/pull/
        ▼
[Servidor Central — Linux — PostgreSQL]
  OC y Superadmin consultan todo consolidado
  Recibe sync de todas las salas
```

---

## Índice

1. [Servidor Central (Linux + PostgreSQL)](#1-servidor-central-linux--postgresql)
2. [Nodo Sala (Windows + SQLite)](#2-nodo-sala-windows--sqlite)
3. [Registrar una sala nueva en el servidor](#3-registrar-una-sala-nueva-en-el-servidor)
4. [Operación diaria](#4-operación-diaria)
5. [Solución de problemas](#5-solución-de-problemas)

---

## 1. Servidor Central (Linux + PostgreSQL)

### 1.1 Requisitos

| Componente | Versión mínima |
|---|---|
| Ubuntu / Debian | 22.04 LTS |
| Python | 3.11+ |
| PostgreSQL | 14+ |
| RAM | 2 GB |
| Disco | 20 GB SSD |

### 1.2 Instalar dependencias del sistema

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3.11 python3.11-venv python3-pip postgresql postgresql-contrib git
```

### 1.3 Crear base de datos PostgreSQL

```bash
sudo -u postgres psql <<EOF
CREATE USER plaft WITH PASSWORD 'contraseña_segura';
CREATE DATABASE plaft_gaming OWNER plaft;
\q
EOF
```

Restringir acceso solo a localhost en `/etc/postgresql/14/main/postgresql.conf`:

```ini
listen_addresses = '127.0.0.1'
```

### 1.4 Clonar y configurar el proyecto

```bash
cd /opt
sudo git clone <url-del-repositorio> plaft
sudo chown -R $USER:$USER /opt/plaft
cd /opt/plaft

python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 1.5 Configurar el `.env` del servidor

```bash
cp .env.example .env
nano .env
```

Valores obligatorios para el servidor central:

```ini
# Django
DJANGO_SECRET_KEY=generar-con-secrets.token_urlsafe-50
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=plaft.tuempresa.com,IP_PUBLICA_DEL_SERVIDOR

# Base de datos
DB_ENGINE=postgres
POSTGRES_DB=plaft_gaming
POSTGRES_USER=plaft
POSTGRES_PASSWORD=contraseña_segura
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432

# Empresa
EMPRESA_NOMBRE=CORPORACIÓN GAMING S.A.C.
MANUAL_VERSION=3.0

# Fernet (generar con el comando de abajo)
PLAFT_FERNET_KEY=<clave-generada>

# Nodo
PLAFT_NODO=SERVER
PLAFT_TRUST_PROXY=True

# Waitress
PLAFT_HOST=127.0.0.1
PLAFT_PORT=8080
PLAFT_THREADS=4
```

Generar `DJANGO_SECRET_KEY`:
```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Generar `PLAFT_FERNET_KEY`:
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 1.6 Migrar y crear superusuario

```bash
source .venv/bin/activate
python manage.py migrate
python manage.py createsuperuser
python manage.py collectstatic --no-input
```

### 1.7 Instalar Caddy (HTTPS automático)

```bash
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update && sudo apt install caddy
```

Crear `/etc/caddy/Caddyfile`:

```
plaft.tuempresa.com {
    reverse_proxy 127.0.0.1:8080
    encode gzip
    header {
        Strict-Transport-Security "max-age=31536000; includeSubDomains; preload"
        X-Frame-Options DENY
        X-Content-Type-Options nosniff
    }
}
```

```bash
sudo systemctl enable caddy
sudo systemctl start caddy
```

### 1.8 Instalar el sistema como servicio systemd

Opción rápida con el script incluido (equivalente Linux de `instalar_servicio.bat`):

```bash
sudo bash tools/instalar_servicio.sh
```

O manualmente — crear `/etc/systemd/system/plaft.service`:

```ini
[Unit]
Description=Sistema PLAFT - Servidor Central
After=network.target postgresql.service

[Service]
Type=simple
User=www-data
WorkingDirectory=/opt/plaft
ExecStart=/opt/plaft/.venv/bin/python serve.py
Restart=always
RestartSec=5
StandardOutput=append:/opt/plaft/logs/servicio.log
StandardError=append:/opt/plaft/logs/servicio_error.log

[Install]
WantedBy=multi-user.target
```

```bash
sudo mkdir -p /opt/plaft/logs
sudo chown www-data:www-data /opt/plaft/logs
sudo systemctl daemon-reload
sudo systemctl enable plaft
sudo systemctl start plaft
```

Verificar:
```bash
sudo systemctl status plaft
curl http://127.0.0.1:8080/ingresar/
```

Para desinstalar:
```bash
sudo bash tools/desinstalar_servicio.sh
```

### 1.9 Firewall

```bash
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 80/tcp    # HTTP (Caddy redirige a HTTPS)
sudo ufw allow 443/tcp   # HTTPS
sudo ufw enable
```

> PostgreSQL y Waitress (8080) **no** se exponen al exterior — solo escuchan en `127.0.0.1`.

### 1.10 Verificar que el servidor está listo

```bash
curl https://plaft.tuempresa.com/ingresar/
# Debe responder 200 OK
```

---

## 2. Nodo Sala (Windows + SQLite)

### 2.1 Requisitos

| Componente | Versión mínima |
|---|---|
| Windows | 10 / 11 (64 bits) |
| Python | 3.11+ |
| RAM | 4 GB |
| Disco | 10 GB libres |
| Internet | Conexión estable (solo para sync nocturna) |

### 2.2 Instalación inicial

1. Copiar la carpeta del proyecto al equipo de la sala.
2. Hacer doble clic en `iniciar.bat` — instala dependencias, crea la BD SQLite y el administrador.
3. Verificar que el sistema abre en `http://127.0.0.1:8081`.

### 2.3 Configurar el `.env` de la sala

Abrir el archivo `.env` generado por `iniciar.bat` y completar:

```ini
# Django
DJANGO_SECRET_KEY=<generado-por-iniciar.bat>
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.10

# Base de datos (SQLite por defecto)
DB_ENGINE=sqlite

# Empresa y sala
EMPRESA_NOMBRE=CORPORACIÓN GAMING S.A.C.
MANUAL_VERSION=3.0

# Fernet (generar uno único por sala)
PLAFT_FERNET_KEY=<clave-generada>

# Nodo sala
PLAFT_NODO=SALA
PLAFT_TRUST_PROXY=False

# Servidor central (datos provistos por el administrador del servidor)
PLAFT_SYNC_URL=https://plaft.tuempresa.com
PLAFT_SYNC_KEY=<api-key-asignada-a-esta-sala>

# Waitress (para que otros equipos de la sala accedan por red local)
PLAFT_HOST=0.0.0.0
PLAFT_PORT=8080
PLAFT_THREADS=4
```

Generar `PLAFT_FERNET_KEY`:
```bat
.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 2.4 Cifrar la configuración

Una vez que el `.env` está completo y verificado:

```bat
.venv\Scripts\python.exe tools\cifrar_config.py cifrar
```

Salida esperada:
```
[OK] Configuración cifrada en: .env.enc
[OK] Clave maestra guardada en: config.key

PRÓXIMOS PASOS:
  1. Haga una copia de seguridad de config.key fuera del servidor
  2. Elimine el .env original:  del .env
  3. El sistema usará .env.enc automáticamente al arrancar
```

**Guardar `config.key` en un USB o gestor de contraseñas antes de eliminar el `.env`.**

```bat
del .env
```

Verificar que el sistema sigue funcionando:
```bat
.venv\Scripts\python.exe tools\cifrar_config.py verificar
.venv\Scripts\python.exe manage.py check
```

### 2.5 Instalar como servicio de Windows

Ejecutar como Administrador (no requiere herramientas externas):
```bat
tools\instalar_servicio.bat
```

Usa `sc.exe` y `pywin32`, ambos incluidos en Windows / `requirements.txt`.
El servicio `PLAFT` arrancará automáticamente con Windows.

Gestión del servicio:
```bat
sc start PLAFT       # iniciar
sc stop  PLAFT       # detener
sc query PLAFT       # ver estado
```

### 2.6 Registrar la tarea de sincronización nocturna

Ejecutar como Administrador:
```bat
tools\registrar_sync.bat
```

Registra la tarea `PLAFT_Sincronizar` que se ejecuta todos los días a las 11:00 PM.

Probar la sincronización manualmente:
```bat
.venv\Scripts\python.exe manage.py sincronizar
```

Salida esperada:
```
Iniciando sincronización → https://plaft.tuempresa.com
1/2 Pull (listas y parámetros)...
  pull OK — 150 listas (0 nuevas), 1 parámetros
2/2 Push (operaciones pendientes)...
  pendientes → clientes:3 ops:12 alertas:2 inusuales:0
  push OK — clientes:3 ops:12 alertas:2 inusuales:0
Sincronización completada exitosamente.
```

---

## 3. Registrar una sala nueva en el servidor

Cada sala necesita una `API key` única generada en el servidor central.

### 3.1 Generar la API key

En el servidor central:

```bash
cd /opt/plaft
source .venv/bin/activate
python manage.py shell
```

```python
import secrets
from core.models import Sala
from sync.models import SalaSync

sala = Sala.objects.get(nombre="Sala Centro")   # nombre exacto de la sala
api_key = secrets.token_urlsafe(32)
SalaSync.objects.create(sala=sala, api_key=api_key)
print(f"API key para '{sala.nombre}': {api_key}")
```

### 3.2 Entregar la API key a la sala

Proporcionar al encargado de la sala:
- `PLAFT_SYNC_URL` — URL del servidor central
- `PLAFT_SYNC_KEY` — la API key generada en el paso anterior

Estos datos se ingresan en el `.env` de la sala antes de cifrarlo (paso 2.3).

Si el servidor central también es Windows, usar los scripts `.bat` equivalentes (misma lógica, NSSM en lugar de systemd):
```bat
tools\instalar_servicio.bat
tools\registrar_sync.bat
```

### 3.3 Verificar la conexión desde la sala

```bat
.venv\Scripts\python.exe manage.py sincronizar
```

Verificar en el servidor que la sala aparece con fecha de última sync:

```bash
python manage.py shell -c "from sync.models import SalaSync; [print(s) for s in SalaSync.objects.all()]"
```

---

## 4. Operación diaria

### Flujo normal

```
Durante el día:
  Cajero registra operaciones → SQLite local
  Sistema verifica listas locales (descargadas en el último pull)

A las 11:00 PM (automático):
  1. Pull  → descarga listas y TC actualizados del servidor
  2. Push  → sube operaciones, clientes, alertas e inusuales del día
  3. Log   → resultado en logs\plaft.log

Al día siguiente:
  OC ve todas las operaciones consolidadas en el servidor central
```

### Sincronización manual

```bat
REM Sync completa (pull + push)
.venv\Scripts\python.exe manage.py sincronizar

REM Solo subir operaciones (sin actualizar listas)
.venv\Scripts\python.exe manage.py sincronizar --solo-push

REM Subir operaciones desde una fecha específica
.venv\Scripts\python.exe manage.py sincronizar --fecha 2026-11-01
```

### Ver log de sincronizaciones

```bat
type logs\plaft.log | findstr /i "sync"
```

---

## 5. Solución de problemas

### La sincronización falla con "API key inválida"

- Verificar que `PLAFT_SYNC_KEY` en el `.env` (o `.env.enc`) coincide exactamente con la registrada en `SalaSync` del servidor.
- Verificar que la sala está marcada como `activa=True` en el servidor.

```bash
# En el servidor
python manage.py shell -c "from sync.models import SalaSync; print(SalaSync.objects.get(sala__nombre='Sala Centro').api_key)"
```

### La sincronización falla con "Connection refused" o timeout

- Verificar que el servicio PLAFT está corriendo en el servidor: `sudo systemctl status plaft`
- Verificar que Caddy está corriendo: `sudo systemctl status caddy`
- Verificar conectividad desde la sala: `curl https://plaft.tuempresa.com/api/sync/estado/`

### El `.env.enc` no se puede descifrar

```bat
REM Verificar integridad
.venv\Scripts\python.exe tools\cifrar_config.py verificar

REM Recuperar contenido (requiere config.key)
.venv\Scripts\python.exe tools\cifrar_config.py descifrar
```

Si se perdió `config.key`, el `.env.enc` no se puede recuperar. Crear un nuevo `.env` desde `.env.example` y volver a cifrar.

### Ver estado de la última sync de una sala (desde el servidor)

```bash
curl -H "X-PLAFT-Key: <api-key-de-la-sala>" https://plaft.tuempresa.com/api/sync/estado/
```

Respuesta:
```json
{
  "ok": true,
  "sala": "Sala Centro",
  "ultima_sync": "2026-11-28T23:00:14.123456+00:00",
  "ultimo_error": null
}
```

### Actualizar el sistema en el servidor

```bash
cd /opt/plaft
source .venv/bin/activate
git pull
pip install -r requirements.txt
python manage.py migrate --no-input
python manage.py collectstatic --no-input
sudo systemctl restart plaft
```

### Actualizar el sistema en una sala

```bat
REM Detener el servicio
net stop PLAFT

REM Actualizar archivos (copiar nueva versión)
REM Instalar nuevas dependencias
.venv\Scripts\python.exe -m pip install -r requirements.txt

REM Aplicar migraciones
.venv\Scripts\python.exe manage.py migrate --no-input

REM Reiniciar el servicio
net start PLAFT
```

---

## Referencia rápida de variables `.env`

| Variable | Servidor | Sala | Descripción |
|---|---|---|---|
| `DJANGO_SECRET_KEY` | ✅ único | ✅ único | Clave secreta Django (50+ chars) |
| `DJANGO_DEBUG` | `0` | `0` | Nunca `1` en producción |
| `DJANGO_ALLOWED_HOSTS` | dominio,IP | `localhost,IP_LAN` | Hosts permitidos |
| `DB_ENGINE` | `postgres` | `sqlite` | Motor de BD |
| `POSTGRES_*` | ✅ | — | Solo en servidor |
| `PLAFT_FERNET_KEY` | ✅ único | ✅ único | Cifrado SMTP (uno por nodo) |
| `PLAFT_NODO` | `SERVER` | `SALA` | Tipo de nodo |
| `PLAFT_SYNC_URL` | — | ✅ | URL del servidor central |
| `PLAFT_SYNC_KEY` | — | ✅ | API key de esta sala |
| `PLAFT_HOST` | `127.0.0.1` | `0.0.0.0` | IP donde escucha Waitress |
| `PLAFT_PORT` | `8080` | `8080` | Puerto de Waitress |
| `PLAFT_TRUST_PROXY` | `True` | `False` | Solo `True` si hay proxy delante |
