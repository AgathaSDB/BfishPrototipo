# Resultados de las pruebas del prototipo Bfish

Borrador de trabajo. La versión consolidada de CP-01, CP-02 y CP-03, con todas las corridas, está en `evidencias/RESULTADOS_PARA_INFORME.md` (10-12-2026). Todos los valores salen de una ejecución real y tienen su archivo de evidencia en `evidencias/`. Entorno acordado por el equipo: Windows con Docker Desktop (PostgreSQL 16), Django y motor de visión por HTTP, sin Ubuntu Server, Nginx ni HTTPS (ver `evidencias/ADAPTACION_PRUEBAS.md`).

## 1. Resumen

| ID | Fecha | Ejecutor | Criterio | Resultado obtenido | Estado | Evidencia |
|---|---|---|---|---|---|---|
| CP-01 | 10-12-2026 11:31 | Claude (asistente IA) en el notebook del equipo, a pedido de Agatha Díaz | 100 % de servicios saludables en 60 s o menos y HTTP 200 del Dashboard en menos de 200 ms (adaptado: HTTP, sin Nginx ni TLS) | 4 de 4 servicios saludables a los 17,0 s. `/login/`: 30 de 30 respuestas HTTP 200, promedio 23,2 ms, p95 42,0 ms, máximo 77,0 ms | Aprobado | `evidencias/CP-01/resumen_20261210_113058.json`, `respuestas_http.csv`, `docker_ps.txt`, `salida_terminal_20261210_113058.txt` |
| CP-02 | | | Operario 403 sin cambios; Supervisor persiste y queda fila en Auditoria_Cambio | | No ejecutada aún | |
| CP-03 | | | Escritura ≤ 50 ms por registro, alerta de merma y evento al Dashboard | | No ejecutada aún | |
| CP-04 | | | mAP50 > 88,0 %, Recall > 85,0 %, inferencia ≤ 300 ms | | No ejecutada aún | |
| CP-05 | | | Error de conteo < 1,0 %, sin identificadores duplicados | | No ejecutada aún | |
| CP-06 | | | VRAM ≤ 80 %, CPU ≤ 75 %, pérdida < 0,5 %, latencia < 1,0 s, reportes < 3,0 s | | No ejecutada aún | |
| CP-07 | | | Flujos críticos sin P1/P2 y usabilidad ≥ 4,0/5,0 | | No ejecutada aún | |

## 2. Valores de los KPI y métricas de rendimiento

| Métrica | Valor | Caso | Evidencia |
|---|---|---|---|
| Tiempo de arranque hasta servicios saludables | Docker 0,6 s; PostgreSQL healthy 4,8 s; backend `/api/salud/` 200 a los 13,1 s; motor de visión `/salud` 200 a los 17,0 s | CP-01 | `evidencias/CP-01/resumen_20261210_113058.json` |
| Respuesta del Dashboard (`/login/`, 30 solicitudes) | Promedio 23,2 ms; p95 42,0 ms; máximo 77,0 ms (la primera solicitud); 0 sobre 200 ms | CP-01 | `evidencias/CP-01/respuestas_http.csv` |
| Respuesta de `/api/salud/` (incluye consulta a PostgreSQL, 30 solicitudes) | Promedio 51,6 ms; p95 68,9 ms; máximo 71,6 ms; 0 sobre 200 ms | CP-01 | `evidencias/CP-01/respuestas_http.csv` |
| KPI 1 (mAP50 y Recall, global y por clase) | Pendiente | CP-04 | |
| KPI 2 (latencia promedio, p95 y máxima) | Pendiente | CP-06 | |
| Uso de VRAM y CPU, pérdida de fotogramas | Pendiente | CP-06 | |
| Error de conteo | Pendiente | CP-05 | |
| Tiempo de escritura por registro | Pendiente | CP-03 | |
| Tiempo de descarga de reportes | Pendiente | CP-06 | |

## 3. Bug Log

Sin incidencias registradas hasta ahora. Detalle en `evidencias/bug_log.csv`.

## 4. Diferencias informe/prototipo

| Tema | Informe | Prototipo | Caso afectado |
|---|---|---|---|
| Sistema operativo y proxy | Ubuntu Server 24.04, Nginx con HTTPS/TLS y WSS | Windows 11 Home, Django servido por HTTP y WebSocket sin cifrar | CP-01, CP-02, CP-03, CP-06 |
| Contenedores | Todos los servicios en Docker con `restart: always` | Solo PostgreSQL 16 en Docker, con `restart: unless-stopped`; Django y el motor de visión corren en el entorno virtual de Windows para usar la GPU | CP-01 |
| Arranque en frío | Reinicio del servidor | Se detienen y arrancan los servicios del prototipo; Docker Desktop no se cerró porque tenía contenedores de otro proyecto en marcha | CP-01 |
| Conjunto de prueba del modelo | 100 imágenes Bfish estratificadas | Validación de LaksData (142 imágenes), sin imágenes de Bfish | CP-04 |

El detalle completo de diferencias de modelo de datos e implementación está en `evidencias/paso0/PASO0_reconocimiento.md` y `evidencias/paso0/ALINEACION_MODELO_DATOS.md`.

## 5. Observaciones

* CP-01: la primera solicitud a `/login/` (77,0 ms) es la más lenta, por la carga inicial del servidor; las 29 siguientes quedaron entre 12,7 y 42,0 ms (ver CSV).
* CP-01: el arranque se midió con Docker Desktop ya activo, porque tenía en marcha los contenedores `proyecto-matomo-matomo-app-1` y `proyecto-matomo-matomo-db-1`, ajenos al prototipo, que no se quisieron interrumpir. Si se quiere medir también el arranque de Docker Desktop, hay que repetir CP-01 con esos contenedores detenidos.
* CP-01: el motor de visión se levantó con la fuente sintética para no depender de una cámara.

## 6. Entorno

Fuente: `evidencias/entorno/entorno.txt` (10-12-2026 11:29).

| Componente | Versión |
|---|---|
| Sistema operativo | Microsoft Windows 11 Home, 10.0.26300, 64 bits |
| CPU / RAM | Intel Core i5-12450H (8 núcleos, 12 hilos) / 31,7 GB |
| GPU | NVIDIA GeForce GTX 1650, 4.096 MiB, controlador 581.83 |
| Docker | Docker 29.1.2 (cliente y servidor), Docker Compose 2.40.3-desktop.1 |
| Base de datos | PostgreSQL 16.16 (imagen `postgres:16-alpine`) |
| Python y paquetes | Python 3.12.10, Django 5.2.19, DRF 3.16.1, Channels 4.3.2, OpenCV 5.1.0, Ultralytics 8.4.226, PyTorch 2.6.0 con CUDA 12.4 |
| Calidad de código | Ruff 0.17.6, coverage 7.18.0 (Flake8 y Locust no instalados) |
