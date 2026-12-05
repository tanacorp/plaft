# Sistema PLAFT – Corporación Gaming S.A.C.

Aplicativo Django + PostgreSQL que implementa el **Manual de prevención y gestión de los riesgos de LA/FT y FP v3.0**
(Res. SBS N° 01015-2026) para salas de casino y máquinas tragamonedas.

Cubre tres frentes:

1. **Declaraciones juradas** – descarga (en blanco o prellenadas) y carga de las DJ firmadas y escaneadas.
2. **Registro de Operaciones (RO)** – captura en caja con umbrales, acumulado diario, verificación en listas,
   retención para supervisor y exportación para la UIF-Perú.
3. **Operaciones inusuales y alertas** – reporte interno (Anexo VIII), análisis del OC y control de plazos del ROS.

---

## Instalación y Ejecución

Requisitos: Python 3.11+ (para producción: PostgreSQL 14+).

### Opción 1: Arranque rápido en Windows (Pruebas con SQLite)
Haga doble clic en `iniciar.bat`. El script se encargará de:
1. Detectar Python y crear el entorno virtual `.venv`.
2. Instalar las dependencias de `requirements.txt`.
3. Crear el archivo `.env` configurado por defecto con SQLite.
4. Aplicar las migraciones (`db.sqlite3`) y pedir la creación del administrador si no existe.
5. Iniciar el servidor de desarrollo en `http://127.0.0.1:8081`.

### Opción 2: Instalación manual

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # Ajuste SECRET_KEY y variables de entorno

# Por defecto usará SQLite (db.sqlite3). Para usar PostgreSQL en producción:
# defina DB_ENGINE=postgres y configure las variables POSTGRES_* o DATABASE_URL en .env

python manage.py migrate
python manage.py createsuperuser
python manage.py seed_demo                             # opcional: salas, usuarios por rol y clientes de prueba
python manage.py runserver
```

Usuarios de `seed_demo` (contraseña `Plaft2026!demo`): `oficial`, `gerente`, `supervisor`, `cajero`, `rrhh`, `auditor`.

### Opción 3: Producción en Windows (servicio + sync nocturna)

Ver guía completa en [`docs/DESPLIEGUE.md`](docs/DESPLIEGUE.md).

Resumen:
```
1. iniciar.bat              → instala dependencias y BD
2. Editar .env              → configurar PLAFT_NODO, PLAFT_SYNC_URL, PLAFT_SYNC_KEY
3. tools\cifrar_config.py   → cifra el .env en .env.enc
4. tools\instalar_servicio.bat  → registra el servicio Windows (requiere Administrador)
5. tools\registrar_sync.bat     → registra la tarea nocturna de sync (requiere Administrador)
```

Pruebas automatizadas (18 casos: umbrales, PEP, listas, fraccionamiento, subida/descarga de DJ, vistas por rol):

```bash
python manage.py test
```

### Estilos (Tailwind)

El CSS ya viene compilado en `static/css/app.css`, sin dependencias de CDN. Si cambia clases en plantillas o
formularios, recompile con el CLI standalone de Tailwind 3.4 (incluye el plugin `forms`):

```bash
./tailwindcss -c frontend/tailwind.config.js -i frontend/app.css -o static/css/app.css --minify
# o con Node:  npm install && npm run build:css
```

### Tareas programadas

| Tarea | Comando | Frecuencia |
|---|---|---|
| Cruce de clientes y personal contra listas | `python manage.py cruzar_listas` | Semanal (Art. 29.4) |
| Sincronización sala → servidor central | `python manage.py sincronizar` | Diario 11 PM (automático) |
| Respaldo de BD y de `media/` | `pg_dump` + copia de `media/` | Diario (Art. 32.5 y 35.4) |

---

## Roles

| Rol | Puede |
|---|---|
| Cajero | Registrar operaciones de su sala, registrar clientes, descargar/subir DJ de clientes, reportar inusuales |
| Supervisor de sala | Lo anterior + aprobar o rechazar operaciones retenidas (Art. 22.7) |
| Oficial de Cumplimiento | Todo: tipo de cambio, listas, alertas, inusuales/ROS, envíos del RO, formatos SBS, anular DJ |
| Gerencia General | Aprobar clientes en régimen reforzado (Art. 19.3) y pagos a terceros (Art. 21.3) |
| RR.HH. | Legajo PLAFT de directores y trabajadores (Anexos IV y V, antecedentes) |
| Auditoría interna | Consulta de RO, clientes, inusuales, alertas y personal |

Los documentos subidos **no se publican** como archivos estáticos: sólo se descargan mediante vistas con control
de rol (deber de reserva, Art. 42). Toda petición autenticada queda en la bitácora de accesos (Art. 35.4).

---

## Cómo se cumple el Manual

| Manual | Implementación |
|---|---|
| Art. 18, 21, Anexo III | Ficha del cliente con la información mínima, PEP, beneficiario y origen de fondos |
| Art. 18.2 | El OC publica el formato SBS vigente en *Formatos*; las salas lo descargan desde ahí |
| Art. 19 | Régimen reforzado automático (no residente, PEP y vinculados, investigados, GAFI, riesgo alto); aprobación de Gerencia |
| Art. 22 | Flujo de caja: búsqueda por documento → ficha → registro → verificación en listas → retención si aplica |
| Art. 23 | Rechazo registrado con motivo interno y mensaje neutro para el cliente |
| Art. 24 | Vigencia de la DJ: 6 meses (reforzado) / 12 meses (general); alerta si no está vigente |
| Art. 25, Anexos IV y V | Legajo del personal, descarga prellenada, carga firmada, control por versión del Manual |
| Art. 29–31 | Listas CSNU / OFAC / UE / internas (carga CSV); detención automática ante coincidencia CSNU; homónimos |
| Art. 32–33 | RO con fotografía de los datos del cliente, edad, cuenta, sala/lugar, TC promedio SBS, premios integrados |
| Art. 32.3 | Umbral normativo US$ 2,500 × TC del mes; umbral interno S/ 3,000 por operación o acumulado del día |
| Art. 33.2 | Acta de entrega obligatoria para premios en especie o > S/ 3,000 |
| Art. 34 | Preparación del envío, Excel con hoja de verificación de integridad y carga de la constancia |
| Art. 35 | Fecha de conservación (5 años) en cada operación e inusual; el RO no se borra ni edita desde el admin |
| Art. 37, Anexo VI | Alertas: fraccionamiento, acumulado, ganador reiterado, cambio de patrón, ingresos, PEP, monto alto, terceros |
| Art. 38–41, Anexo VIII | Reporte interno, análisis del OC, plazo de 15 días, plazo de 24 h para ROS, descarga del Anexo VIII |
| Anexo VII | Formato de contingencia descargable y marca de "digitalizada desde contingencia" (24 h) |
| Anexo X | Registro de salas y verificación de los supuestos del párrafo 4.1 |

### Pendientes que dependen de la Empresa

- **Art. 34.3**: periodicidad y estructura exacta de la Plantilla RO del Portal PLAFT. El Excel exporta todos los
  campos del Art. 32.4; ajuste `operaciones/exportar.py` cuando confirme la plantilla vigente.
- **Formato SBS de DJ (Art. 18.2)**: descárguelo del Portal PLAFT y publíquelo en *Formatos* como Oficial de Cumplimiento.
- Módulos no incluidos en esta versión: proveedores (Art. 27), capacitación (Título XI), IAOC y matriz de riesgos.
  El modelo está preparado para agregarlos como nuevas apps.

---

## Modelo de datos (PostgreSQL)

```
core_usuario ─┬─< operaciones_operacion >── clientes_cliente ──< clientes_declaracioncliente
              │          │   └─< operaciones_alerta >──┘   └──< clientes_familiarpep
core_sala ────┴──────────┤
                         └─< operaciones_operacioninusual (M2M alertas)
core_parametromensual      (TC promedio SBS y umbrales por mes)
core_listavigilancia       (CSNU, OFAC, UE, internas)
core_plantillaformato      (formatos SBS publicados)
core_bitacoraacceso        (registro de accesos)
personal_colaborador ──< personal_declaracionpersonal / estudiocolaborador / experienciacolaborador
operaciones_envioro ──< operaciones_operacion (envío UIF)
```

Restricciones relevantes: documento único por cliente y por colaborador, `monto > 0` en el RO, índices por
cliente+fecha, sala+fecha, estado y umbral normativo. Los archivos se guardan con nombre aleatorio y hash SHA-256.

## Producción

- `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY` propio, HTTPS (las cookies seguras se activan solas con DEBUG=0).
- Servidor WSGI: **Waitress** en Windows (`python serve.py`), Gunicorn en Linux.
- `python manage.py collectstatic` y servir `staticfiles/` con Caddy/Nginx; **no** exponer `media/`.
- Respaldo diario y prueba de recuperación semestral (Art. 35.4).
- Guía completa de despliegue multisala: [`docs/DESPLIEGUE.md`](docs/DESPLIEGUE.md).

## Estructura de carpetas relevante

```
plaft/
├── iniciar.bat          # Arranque rápido en Windows (desarrollo/pruebas)
├── serve.py             # Servidor de producción con Waitress
├── manage.py            # CLI de Django
├── requirements.txt
├── .env.example         # Plantilla de configuración
├── docs/
│   └── DESPLIEGUE.md    # Guía completa: servidor central + nodo sala
├── tools/
│   ├── cifrar_config.py         # Cifra el .env en .env.enc
│   ├── instalar_servicio.bat    # Registra el servicio Windows
│   ├── desinstalar_servicio.bat
│   ├── registrar_sync.bat       # Registra la tarea nocturna de sync
│   ├── iniciar.sh               # Arranque rápido en Linux/Mac
│   ├── docker-compose.yml       # PostgreSQL local para pruebas
│   ├── nssm.exe                 # Colocar aquí (descargar de nssm.cc)
│   └── LEAME.md
├── config/              # settings.py, urls.py, wsgi.py
├── core/                # Usuarios, salas, empresas, listas, parámetros
├── clientes/            # Fichas de clientes y DJ
├── operaciones/         # RO, alertas, inusuales, envíos UIF
├── personal/            # Colaboradores, capacitaciones
├── sync/                # API REST de sincronización sala ↔ servidor
└── templates/
```
