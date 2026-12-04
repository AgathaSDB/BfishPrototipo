# Prototipo Bfish — Control de calidad automatizado con visión computacional

Prototipo del **Sistema Automatizado de Control de Calidad** para la línea de producción primaria de
Procesadora Bfish (Maullín). Detecta defectos en filetes de salmón con **YOLOv8 + ByteTrack**, registra
la trazabilidad en **PostgreSQL**, escala alertas de merma sobre **2 %** y las muestra en tiempo real en un
**Dashboard web Django** (WebSockets).

Proyecto de Título TIHI84 — Pablo Sabat Núñez, Agatha Díaz, Benjamín Rebolledo.

> **Estado:** prototipo funcional en etapa de desarrollo. Mientras no exista un modelo entrenado con
> imágenes reales de filetes, el motor de visión funciona con un **detector simulado** que genera filetes
> y defectos sintéticos sobre el video (de la cámara del iPhone o de una cinta generada). Cuando entrenen el
> modelo, basta con cambiar `--detector simulado` por `--detector yolo --pesos modelos/best.pt`.

---

## Arquitectura

```
 Cámara (iPhone hoy / Basler GigE IP67 en planta)
        │  frames en RAM
        ▼
 ┌──────────────── Motor de visión (vision/) ────────────────┐
 │ OpenCV → YOLOv8 + ByteTrack → agregación por filete       │──── MJPEG :8001 ──┐
 └───────────────────────────────┬───────────────────────────┘                    │
                                 │ JSON por socket TCP :9500 (I_Ingesta_Inferencias)
                                 ▼                                                │
 ┌──────────────── Backend Django (backend/) ────────────────┐                    │
 │ Reglas de negocio · RBAC · buffer local · reportes        │                    │
 │ Django Channels (WebSockets) · DRF (REST)                 │◄── Nginx TLS :443 ─┘
 └───────────────┬───────────────────────────────────────────┘        ▲
                 │ ORM                                                │ HTTPS / WSS
                 ▼                                                    │
          PostgreSQL 16                                   Dashboard (estación del operario)
```

| Capa (informe §3.7) | Implementación |
|---|---|
| Adquisición | `vision/bfish_vision/fuentes.py` — Basler (pypylon), webcam/iPhone, URL RTSP/HTTP, archivo, sintética. Reconexión cada 3 s. |
| Procesamiento e inferencia | `detectores.py` (YOLOv8 + ByteTrack / simulado), `agregador.py` (una decisión por filete al cruzar la línea) |
| Lógica de negocio | `backend/calidad/services.py` (turnos, merma > 2 %, umbrales, medidas correctivas), `ingesta.py` (TCP/HTTP + buffer) |
| Persistencia | `backend/calidad/models.py` — 4 entidades del Anexo 5 (24 atributos) + 2 tablas auxiliares |
| Presentación | `backend/templates/`, `backend/static/js/dashboard.js` (WebSocket con respaldo de polling cada 1 s) |

---

## Instalación rápida en Windows

Abra **PowerShell** (no requiere administrador) y pegue:

```powershell
irm https://raw.githubusercontent.com/AgathaSDB/BfishPrototipo/main/scripts/windows/instalar.ps1 | iex
```

Instala Git y Python 3.12 si faltan, clona el proyecto en `%USERPROFILE%\BfishPrototipo`, crea el entorno
virtual, instala las dependencias y prepara la base de datos con usuarios demo. Luego:

```powershell
cd $env:USERPROFILE\BfishPrototipo
powershell -ExecutionPolicy Bypass -File scripts\windows\iniciar_demo.ps1
# con el iPhone por WiFi:  ... iniciar_demo.ps1 -Fuente http://IP-DEL-IPHONE:4747/video
```

Para instalar también YOLOv8/PyTorch: `powershell -ExecutionPolicy Bypass -File scripts\windows\instalar.ps1 -ConYolo`.

## Opción A — Demo local sin Docker (recomendada para probar con el iPhone)

Requisitos: Python 3.12 y Git. Usa SQLite y comunicación HTTP para no instalar PostgreSQL ni Redis.

```bash
git clone <url-del-repo> && cd bfish-prototipo
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate

# 1) Backend
pip install -r backend/requirements.txt
python scripts/descargar_estaticos.py          # Bootstrap y Chart.js (una sola vez)
cd backend
export DB_ENGINE=sqlite DJANGO_DEBUG=true STREAM_URL=http://localhost:8001/stream.mjpg
#   Windows PowerShell:  $env:DB_ENGINE="sqlite"; $env:DJANGO_DEBUG="true"; $env:STREAM_URL="http://localhost:8001/stream.mjpg"
python manage.py migrate
python manage.py crear_usuarios_demo           # operario / supervisor / admin  (clave: Bfish2026!)
python manage.py poblar_demo --turnos 20       # opcional: historial para reportes
python manage.py runserver                     # http://localhost:8000
```

En **otra terminal** (con el mismo entorno virtual activado):

```bash
pip install -r vision/requirements-demo.txt    # o vision/requirements.txt para usar YOLO
cd vision
python -m bfish_vision --fuente sintetica --detector simulado --transporte http
```

Abra http://localhost:8000, ingrese como `supervisor`, **abra un turno** (marque la verificación óptica) y
verá pasar los filetes con sus alertas de retiro.

### Usar la cámara del iPhone

* **Mac (Continuity Camera):** con el iPhone cerca y la misma cuenta de Apple, aparece como cámara.
  Busque su índice y úselo como fuente:
  ```bash
  python -m bfish_vision.listar_camaras
  python -m bfish_vision --fuente 1 --detector simulado --transporte http
  ```
* **Windows o Mac por WiFi:** instale en el iPhone una app que transmita la cámara por la red local
  (por ejemplo, DroidCam) y use la URL que muestra la app:
  ```bash
  python -m bfish_vision --fuente http://IP-DEL-IPHONE:4747/video --detector simulado --transporte http
  ```

Opciones útiles: `--prob-defecto 0.1` (más defectos en la demo), `--decision linea --linea 0.6` (decidir al cruzar una línea, para cinta; `--ver-linea` la dibuja), `--sentido -1` (cinta de derecha a izquierda), `--mostrar` (ventana local de OpenCV).

---

## Opción B — Docker Compose (fiel al despliegue On-Premise del informe)

Incluye PostgreSQL 16, Redis (capa de canales), Django/Daphne, servidor TCP de ingesta, Nginx con TLS
y, opcionalmente, el motor de visión.

```bash
cp .env.example .env          # cambie las contraseñas y el token
docker compose --profile vision up -d --build      # todo, con cinta sintética
```

Abra **https://localhost** (certificado autofirmado: acepte la advertencia del navegador).

| Escenario | Comando |
|---|---|
| Servidor de planta con GPU RTX 3070 | `docker compose -f docker-compose.yml -f docker-compose.gpu.yml --profile vision up -d` |
| Backend en Docker + motor nativo con iPhone (Mac/Windows) | en `.env`: `VISION_UPSTREAM=host.docker.internal:8001`; luego `docker compose up -d` y `cd vision && python -m bfish_vision --fuente 1 --token <INGESTA_TOKEN>` |
| Cámara Basler en planta | `VISION_FUENTE=basler:192.168.10.2` y `pip install -r vision/requirements-basler.txt` |

En Linux, si el motor corre nativo, use la IP del equipo en `VISION_UPSTREAM` (p. ej. `192.168.10.10:8001`).

Para arranque automático y respaldos nocturnos en Ubuntu Server 24.04, copie el proyecto a
`/opt/bfish-prototipo` e instale las unidades de `deploy/systemd/` (`bfish.service`,
`bfish-respaldo.timer`).

---

## Entrenamiento del modelo YOLOv8 (cuando tengan el dataset)

1. **Capturar imágenes** (por sesión/lote, para evitar *data leakage*):
   `python entrenamiento/capturar_dataset.py --fuente 1 --lote L001`
2. **Etiquetar en Roboflow** con 5 clases: `filete`, `hematoma`, `espina`, `anomalia_corte`,
   `descoloracion` (la clase `filete` es obligatoria: permite el tracking y contar piezas conformes).
   Exportar en formato *YOLOv8* (ver `entrenamiento/data.yaml.ejemplo`).
3. **Entrenar** (transfer learning):
   `python entrenamiento/entrenar.py --data ../datasets/bfish/data.yaml --modelo yolov8s.pt`
4. **Evaluar** (prueba de caja negra, KPI 1: mAP > 88 %, Recall > 85 %, inferencia ≤ 300 ms):
   `python entrenamiento/evaluar.py --pesos modelos/best.pt --data ../datasets/bfish/data.yaml`
5. **Usar:** `python -m bfish_vision --detector yolo --pesos modelos/best.pt --dispositivo 0`
   (`--dispositivo mps` en Mac con Apple Silicon, `cpu` sin GPU).

---

## Usuarios y roles (RBAC, ISO/IEC 27001 A.5.15 / A.8.2)

| Rol | Puede |
|---|---|
| Operario | Ver streaming, alertas de retiro y estadísticas del turno |
| Supervisor de Calidad | + abrir/cerrar turno, ajustar umbrales, registrar medidas correctivas, reportes PDF/CSV |
| Administrador | + gestionar usuarios y perfiles, panel `/admin/` |

Contraseñas con PBKDF2 + sal (campo `password_hash`), sesiones que expiran tras 15 min de inactividad
(excepto la pantalla de monitoreo continuo) y auditoría de cambios en `logs/auditoria.log` y en la entidad `Alerta`.

---

## Reglas de negocio implementadas

* **Decisión por filete:** cada pieza se evalúa una sola vez, cuando su centro cruza la línea de decisión;
  es *Defectuoso* si algún defecto asociado a su caja supera el umbral de confianza (por defecto 0,50).
* **Alerta de Defecto Unitario:** por cada filete defectuoso → panel rojo «RETIRAR PIEZA» con cuenta regresiva
  (3,0 s de tránsito − latencia medida).
* **Alerta de Merma Crítica:** tasa del turno > umbral (2 %) después de un mínimo de 20 filetes. No se repite
  mientras no se registre la medida correctiva; tras ella se reevalúa cada 20 filetes nuevos.
* **Resiliencia:** reconexión de cámara cada 3 s, buffer JSON en disco si PostgreSQL cae (se sincroniza
  automáticamente cada 10 s), *polling* HTTP cada 1 s si se cae el WebSocket, `restart: always` en Docker.
* **KPI 2 (latencia):** el Dashboard mide `t_render − t_captura` por cada alerta y lo registra en `logs/latencias.csv`.

### Contrato JSON del motor de visión (`I_Ingesta_Inferencias`)

```json
{"tipo": "inferencia", "token": "…", "id_filete": "uuid4", "timestamp_captura": 1764633600123.4,
 "resultado": "Defectuoso", "clase_defecto": "Hematoma", "confianza_yolo": 0.91, "track_id": 12}
```
Acuse: `{"ok": true, "resultado": {...}, "config": {"umbral_confianza": 0.5, ...}}`. Clases válidas:
`Hematoma`, `Espina`, `Anomalia de corte`, `Descoloracion`.

---

## Pruebas y calidad de código

```bash
pip install -r backend/requirements-dev.txt
cd backend && pytest --cov            # caja blanca: servicios, RBAC, ingesta, buffer, WebSocket, reportes < 3 s
cd ../vision && pytest -q tests       # tracking/conteo, emisor TCP, fuente resiliente, streaming
cd .. && ruff check . && ruff format --check .   # PEP 8
```

GitHub Actions (`.github/workflows/ci.yml`) ejecuta todo contra PostgreSQL 16 en cada *push* y exige
cobertura ≥ 80 %.

Respaldo/restauración cifrados: `scripts/respaldo_bd.sh` y `scripts/restaurar_bd.sh` (pg_dump + GPG AES-256).

---

## Diferencias respecto al informe (para documentar)

* Se agregaron dos tablas auxiliares: `configuracion_sistema` (umbrales vigentes) y `medida_correctiva`
  (acción registrada por el Supervisor, Proceso 3 del BPMN). Las 4 entidades del Anexo 5 se mantienen tal cual.
* Se agregó **Redis** como capa de mensajería de Django Channels entre el proceso de ingesta TCP y el servidor web.
* La merma que calcula el sistema es la **tasa de filetes descartados / filetes procesados** del turno; el KPI 4
  en kilogramos requiere el pesaje de la planta.
* Las librerías del frontend se sirven localmente (la red de planta no tiene Internet).
