# Prototipo Bfish — Control de calidad automatizado con visión computacional

Prototipo del **Sistema Automatizado de Control de Calidad** para la línea de producción primaria de
Procesadora Bfish (Maullín). Detecta defectos en filetes de salmón con **YOLOv8 + ByteTrack**, registra
la trazabilidad en **PostgreSQL**, escala alertas de merma sobre **2 %** y las muestra en tiempo real en un
**Dashboard web Django** (WebSockets).

Proyecto de Título TIHI84 — Pablo Sabat Núñez, Agatha Díaz, Benjamín Rebolledo.

> **Estado:** prototipo funcional para la defensa. El motor usa un modelo **YOLOv8n pre-entrenado con el
> dataset público LaksData** (`vision/modelos/best.pt`, ver `docs/laksdata.md`) sobre la cámara del teléfono o
> la webcam del computador. Sin modelo, funciona con un **detector simulado** que genera filetes y defectos
> sintéticos. Guía paso a paso de la demostración: **`docs/demo_defensa.md`**.

---

## Arquitectura

```
 Cámara (teléfono o webcam hoy / Basler GigE IP67 en planta)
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
| Adquisición | `vision/bfish_vision/fuentes.py` — Basler (pypylon), webcam, teléfono (DroidCam por WiFi), URL RTSP/HTTP, archivo, sintética. Reconexión cada 3 s. Cambio de cámara en vivo desde el Dashboard. |
| Procesamiento e inferencia | `detectores.py` (YOLOv8 + ByteTrack / simulado), `agregador.py` (una decisión por filete), `anotador.py` (video anotado e imagen de evidencia), `telemetria.py` (CSV de rendimiento) |
| Lógica de negocio | `backend/calidad/services.py` (turnos, merma > 2 %, umbrales, medidas correctivas), `ingesta.py` (TCP/HTTP + buffer) |
| Persistencia | `backend/calidad/models.py` — 4 entidades del Anexo 5 (24 atributos) + 4 tablas auxiliares |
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
# o con doble clic: scripts\windows\DEMO_TELEFONO.cmd  /  scripts\windows\DEMO_WEBCAM.cmd
```

Para instalar también YOLOv8/PyTorch: `powershell -ExecutionPolicy Bypass -File scripts\windows\instalar.ps1 -ConYolo`.

### Lanzadores de Windows (doble clic en `scripts\windows\`)

| Archivo | Para qué sirve |
|---|---|
| `DEMO_TELEFONO.cmd` | Inicia la demo con la cámara del teléfono (DroidCam); pide la IP o usa la última |
| `DEMO_WEBCAM.cmd` | Inicia la demo con la webcam del computador |
| `PRUEBA_VIDEO.cmd` | Demo sin cámara, con `vision\videos\prueba_defectos.mp4` |
| `DETENER_DEMO.cmd` | Detiene el backend y el motor de visión |
| `ACTUALIZAR.cmd` | Descarga la última versión desde GitHub |
| `REINICIAR_DATOS_DEMO.cmd` | Borra turnos, fotos y bitácoras de prueba y recrea usuarios e historial de ejemplo |
| `ENTRENAR_MODELO.cmd` / `EVALUAR_MODELO.cmd` | Reentrena o evalúa YOLOv8 (resultados en `resultados_modelo\`) |

### Carpetas locales que no van a GitHub

| Carpeta | Contenido |
|---|---|
| `datasets\laksdata_yolo\` | Imágenes y etiquetas para entrenar |
| `vision\modelos\` | `best.pt` (modelo en uso), `best_sin_aumento.pt` y `metricas.json` (KPI 1) |
| `resultados_modelo\` | Curvas, matrices de confusión y evaluación del modelo (evidencia para la tesis) |
| Contenedor Docker `bfish-postgres` (volumen `bfish-bd_bfish_pgdata`), `backend\media\`, `backend\logs\` | Base de datos PostgreSQL 16 de la demo (`docker-compose.bd.yml`, la levantan solos los lanzadores), fotos de evidencia y bitácoras. Sin Docker: `iniciar_demo.ps1 -BaseDatos sqlite` |
| `vision\videos\`, `vision\logs\` | Video de prueba y telemetría del motor |

## Opción A — Demo local sin Docker (recomendada para probar con el teléfono)

Requisitos: Python 3.12 y Git. Usa SQLite y comunicación HTTP para no instalar PostgreSQL ni Redis.

```bash
git clone <url-del-repo> && cd bfish-prototipo
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate

# 1) Backend
pip install -r backend/requirements.txt
python scripts/descargar_estaticos.py          # Bootstrap y tipografía (una sola vez)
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

### Usar la cámara del teléfono o la webcam

* **Desde el Dashboard (recomendado):** inicie el motor con `--fuente auto` y elija la cámara en el panel
  «Cámara» bajo el video (operario y supervisor). Para el teléfono basta escribir la IP que muestra DroidCam
  (el puerto 4747 se completa solo). El cambio se aplica en vivo, sin reiniciar.
* **Por consola, teléfono por WiFi:** instale DroidCam en el teléfono y use la URL que muestra la app:
  ```bash
  python -m bfish_vision --fuente http://IP-DEL-TELEFONO:4747/video --detector yolo --transporte http
  ```
* **Mac (Continuity Camera):** el teléfono aparece como una cámara más; busque su índice con
  `python -m bfish_vision.listar_camaras` y úselo como `--fuente 1`.

Opciones útiles: `--prob-defecto 0.1` (más defectos en la demo), `--decision linea --linea 0.6` (decidir al
cruzar una línea, para cinta; `--ver-linea` la dibuja), `--sentido -1` (cinta de derecha a izquierda),
`--confianza-filete 0.75` (confianza mínima para contar una pieza), `--telemetria logs/telemetria.csv`
(CSV por segundo para la prueba de estrés), `--mostrar` (ventana local de OpenCV).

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
| Backend en Docker + motor nativo con teléfono o webcam (Mac/Windows) | en `.env`: `VISION_UPSTREAM=host.docker.internal:8001`; luego `docker compose up -d` y `cd vision && python -m bfish_vision --fuente 1 --token <INGESTA_TOKEN>` |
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

## Datos

**Origen de las imágenes del modelo vigente.** `vision/modelos/best.pt` (04/12/2026) se entrenó con el dataset
público **LaksData** (Singh et al., 2026, *Data in Brief* 66, https://doi.org/10.1016/j.dib.2026.112771), con
fotos de filetes de salmón tomadas en la planta Lerøy (Noruega) y en el laboratorio NMBU, más 150 imágenes con
hematomas sintéticos. Aún no se entrena con imágenes de Procesadora Bfish. Detalle en `docs/laksdata.md`.

**Clases del modelo** (`data.yaml` y `model.names` de `best.pt`): `0 filete`, `1 hematoma`, `2 espina`,
`3 anomalia_corte`, `4 descoloracion`. `espina` y `anomalia_corte` no tienen ejemplos en LaksData.

**Partición** (`datasets/laksdata_yolo`, por imagen, 80/20 con semilla fija):

| Partición | Imágenes | Detalle |
|---|---|---|
| train | 776 | 566 Lerøy, 60 laboratorio NMBU y 150 con hematomas sintéticos |
| val | 142 | Lerøy |
| test | 0 | No existe: el KPI 1 debe medirse con imágenes propias de Bfish |

Fuente: `evidencias/CP-04/AUDITORIA_PASO1.md`.

**Confidencialidad.** Las imágenes y etiquetas que se capturen en Procesadora Bfish **no se publican** en este
repositorio por confidencialidad de la empresa: sus carpetas están excluidas en `.gitignore` (`datasets/`,
`datasets/bfish/`, `datasets/capturas/` y las carpetas `datos_bfish`, `imagenes_bfish` y `etiquetas_bfish`).
Tampoco se versiona LaksData; antes de redistribuir sus archivos hay que verificar su licencia en DataverseNO.

---

## Usuarios y roles (RBAC, ISO/IEC 27001 A.5.15 / A.8.2)

| Rol | Puede |
|---|---|
| Operario | Ver streaming, alertas de retiro con su evidencia, confirmar el retiro de la pieza, estadísticas del turno, cambiar de cámara |
| Supervisor de Calidad | + abrir/cerrar turno (Turno A o B), ajustar umbrales, registrar medidas correctivas, reportes PDF/CSV y trazabilidad por turno |
| Administrador | + gestionar usuarios y perfiles, panel `/admin/` |

Contraseñas con PBKDF2 + sal (campo `password_hash`), sesiones que expiran tras 15 min de inactividad
(excepto la pantalla de monitoreo continuo) y auditoría de cambios en `logs/auditoria.log` y en la entidad `Alerta`.

---

## Reglas de negocio implementadas

* **Decisión por filete (una sola vez por pieza, gracias a ByteTrack):** es *Defectuoso* apenas un defecto
  sobre el umbral de confianza (por defecto 0,50) se confirma en 3 fotogramas dentro de su caja; si no, es
  *Conforme* cuando sale de la imagen o tras ~6 s a la vista. Se descartan destellos (< 8 fotogramas) y objetos
  con confianza media de filete < 0,75. Las detecciones bajo el umbral se dibujan como «posible …» y no cuentan.
  Para una cinta real existe el modo `--decision linea` (cruce de una línea vertical).
* **Alerta de defecto (tipo `Defecto`):** por cada filete defectuoso → panel rojo «Retirar pieza» sobre el video, con
  el fotograma de evidencia, la cuenta regresiva (3,0 s de tránsito − latencia medida) y el botón
  «Pieza retirada», que registra el tiempo de reacción del operario. También se muestra si el WebSocket cae.
* **Panel didáctico:** la franja de estado dice en una frase cómo está la línea (en control, cerca del
  límite, merma crítica o detenida) y cuatro tarjetas explican cada indicador (merma, rapidez de la alerta,
  retiro de piezas y disponibilidad) con su valor, su meta, un medidor y «¿Cómo se calcula?».
* **Evidencia de defectos:** el motor envía un JPEG del filete con el defecto marcado; se guarda en
  `media/evidencias/AAAA/MM/DD/<id_filete>.jpg`, se ve en la galería del Dashboard y en la trazabilidad del
  turno, y solo se entrega con sesión iniciada.
* **Alerta de merma (tipo `Merma`):** tasa del turno > umbral (2 %) después de un mínimo de 20 filetes. No se
  repite mientras no se registre la medida correctiva (causa, acción aplicada y resultado); tras ella se
  reevalúa cada 20 filetes nuevos. Estados de toda alerta: `Activa` → `Atendida` (retiro confirmado o medida
  registrada) → `Cerrada` (al cerrar el turno).
* **Auditoría (`auditoria_cambio`, solo inserciones):** apertura y cierre de turnos, pesaje de merma, cambios de
  umbral (cada cambio crea una `configuracion_umbral` nueva), medidas correctivas y altas, cambios y
  desactivaciones de usuarios, con valor anterior y nuevo en JSON. Disparadores de base de datos impiden
  modificar o borrar filas.
* **Resiliencia:** reconexión de cámara cada 3 s, buffer JSON en disco si PostgreSQL cae (se sincroniza
  automáticamente cada 10 s), *polling* HTTP cada 1 s si se cae el WebSocket, `restart: always` en Docker.
* **KPI 2 (latencia):** el Dashboard mide `t_render − t_captura` por cada alerta; se guarda por filete y en
  `logs/latencias.csv`, y la trazabilidad del turno muestra el promedio y el p95.
* **KPI 3 (disponibilidad):** tiempo con la cámara conectada según los latidos del motor (cada 2 s) / duración
  del turno.
* **Prueba de aceptación (UAT):** tasa de retiro confirmado (meta ≥ 90 %) y reacción promedio (meta ≤ 2,0 s)
  por turno, en la página de trazabilidad y en los reportes.

### Contrato JSON del motor de visión (`I_Ingesta_Inferencias`)

```json
{"tipo": "inferencia", "token": "…", "id_filete": "uuid4", "timestamp_captura": 1764633600123.4,
 "resultado": "Defectuoso", "clase_defecto": "Hematoma", "confianza_yolo": 0.91, "id_track": 1532,
 "track_id": 12, "evidencia_jpg": "<JPEG en base64, solo si es Defectuoso>"}
```
Acuse: `{"ok": true, "resultado": {...}, "config": {"umbral_confianza": 0.5, ...}}`. Clases válidas (dominio
de `clase_defecto`, Anexo 8): `Hematoma`, `Espina o agalla`, `Anomalía de corte`, `Descoloración`.

`id_track` es el número de pieza que se guarda en `registro_filete` con `UNIQUE (id_turno, id_track)`: una
pieza ya contada en el turno se rechaza (`id_track_duplicado`). ByteTrack vuelve a numerar desde 1 cada vez
que el motor o la cámara se reinician, así que el motor asigna a cada pieza decidida el siguiente número de un
contador guardado en `vision/logs/ultimo_id_track.txt`; `track_id` es el número interno de ByteTrack y solo
sirve para depurar. Un motor antiguo que envía solo `track_id` sigue siendo aceptado.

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

Respaldo/restauración cifrados: `scripts/respaldo_bd.sh` y `scripts/restaurar_bd.sh` (pg_dump + GPG AES-256,
incluye las imágenes de evidencia).

---

## Diferencias respecto al informe (para documentar)

* Las 8 entidades del Anexo 8 (Tabla A7) se implementan con los mismos nombres de tabla y columna: `rol`,
  `usuario`, `configuracion_umbral`, `lote_turno`, `registro_filete`, `alerta`, `medida_correctiva` y
  `auditoria_cambio` (55 columnas más el atributo derivado `total_filetes`, que se calcula con COUNT).
  Se suman tres tablas auxiliares que no alteran esas entidades: `seguimiento_defecto` (evidencia, latencia y
  retiro de cada filete defectuoso), `disponibilidad_turno` (KPI 3 y desconexiones de cámara) y
  `parametro_operacion` (cámara activa y mínimo de 20 filetes para evaluar la merma).
* La cámara del prototipo es un teléfono (DroidCam por WiFi) o la webcam del computador; en planta se usa la
  Basler GigE IP67 (`--fuente basler:IP`).
* El modelo se pre-entrenó con el dataset público LaksData más 150 imágenes con hematomas sintéticos; el KPI 1
  debe medirse con imágenes propias de Bfish.
* Se agregó **Redis** como capa de mensajería de Django Channels entre el proceso de ingesta TCP y el servidor web.
* La merma que calcula el sistema es la **tasa de filetes descartados / filetes procesados** del turno; el KPI 4
  en kilogramos requiere el pesaje de la planta.
* Las librerías del frontend se sirven localmente (la red de planta no tiene Internet).

---

## Licencia

Este proyecto se publica bajo la **GNU Affero General Public License v3.0** (AGPL-3.0); el texto completo está
en [`LICENSE`](LICENSE). Se eligió esta licencia porque el motor de visión usa **Ultralytics YOLOv8**, que se
distribuye bajo AGPL-3.0.

* **Código fuente para usuarios por red.** Quien use el sistema a través de la red (el Dashboard web) puede
  obtener el código fuente completo en este repositorio: https://github.com/AgathaSDB/BfishPrototipo. El pie de
  cada página del Dashboard muestra la licencia y el enlace.
* **Componentes de terceros con licencias propias:**

| Componente | Licencia |
|---|---|
| Ultralytics YOLOv8 | AGPL-3.0 |
| Tipografía Barlow y Barlow Condensed (servidas localmente) | SIL Open Font License 1.1 |
| Django, Django REST Framework, Channels, Daphne | BSD-3-Clause |
| Bootstrap (servido localmente) | MIT |
| PyTorch | BSD-3-Clause |
| OpenCV | Apache-2.0 |
| psycopg 3 | LGPL-3.0 |
| PostgreSQL | PostgreSQL License |
| Dataset LaksData (no se versiona) | Ver su ficha en DataverseNO |
