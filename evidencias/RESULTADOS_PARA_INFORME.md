# Resultados de las pruebas del prototipo Bfish (CP-01, CP-02 y CP-03)

Documento de traspaso para completar el informe de título. Cada valor sale de una ejecución real del 10/12/2026 en el notebook del equipo y tiene su archivo de respaldo dentro de `evidencias.zip` (las rutas de este documento son relativas a la carpeta `evidencias/`). Lo que no se midió dice "No medido". Se informan todas las corridas, incluidas las interrumpidas y las que fallaron.

Código del prototipo usado: repositorio `AgathaSDB/BfishPrototipo`, rama `main`. CP-01 a CP-03 corrieron con el código de los commits del 10/12/2026 entre `c429594` (11:20) y `7b89eb3` (12:35); las re-pruebas unitarias, con `065dd3a` y `b7dabe2`.

---

## 1. Entorno real del prototipo

Fuente principal: `entorno/entorno.txt` (tomado el 10/12/2026 a las 11:29).

| Tema | Valor real |
|---|---|
| Sistema operativo | Microsoft Windows 11 Home, versión 10.0.26300, 64 bits. No se usa Ubuntu Server. |
| Equipo | Notebook "NALA": Intel Core i5-12450H (8 núcleos, 12 hilos), 31,7 GB de RAM |
| GPU | NVIDIA GeForce GTX 1650, 4.096 MiB de VRAM, controlador 581.83 |
| CUDA | Disponible: PyTorch 2.6.0+cu124, CUDA 12.4, `torch.cuda.is_available()` = True |
| Docker | Sí, Docker Desktop: Docker 29.1.2 (cliente y servidor), Docker Compose v2.40.3-desktop.1 |
| Contenedores del prototipo | Uno solo: `bfish-postgres` (imagen `postgres:16-alpine`), definido en `docker-compose.bd.yml`, publicado en 127.0.0.1:5432, estado *healthy*, política de reinicio `unless-stopped` |
| Otros contenedores en el equipo | `proyecto-matomo-matomo-app-1` (matomo:latest) y `proyecto-matomo-matomo-db-1` (mariadb:10.11), ajenos al prototipo |
| Por qué no todo está en Docker | Django y el motor de visión corren en el entorno virtual de Windows (`.venv`) para que YOLOv8 use la GPU sin configurar GPU dentro de Docker. El repositorio trae `docker-compose.yml` con todos los servicios (db, redis, web, ingesta, vision, nginx) y `restart: always`, pero no se usó en las pruebas. |
| Python | 3.12.10 |
| Django | 5.2.19 |
| Django REST Framework | 3.16.1 |
| Django Channels | 4.3.2 (capa de canales en memoria, `InMemoryChannelLayer`, porque no hay Redis) |
| Daphne | 4.2.3 |
| PostgreSQL | 16.16 (`PostgreSQL 16.16 on x86_64-pc-linux-musl`), conector psycopg 3.3.9 |
| Ultralytics / YOLOv8 | Ultralytics 8.4.226; modelo YOLOv8n (`vision/modelos/best.pt`) |
| OpenCV | 5.1.0 (`opencv_python` 5.1.0.95) |
| Servidor web | `python manage.py runserver 8000`. Como `daphne` está en `INSTALLED_APPS`, ese comando levanta el servidor de desarrollo ASGI de Daphne, que atiende HTTP y WebSocket en el mismo puerto. No se usa Uvicorn. |
| Nginx | No se usa. El repositorio tiene `nginx/bfish.conf.template`, pero no está instalado en el equipo. |
| Protocolo | HTTP y WebSocket sin cifrar (`http://localhost:8000`, `ws://localhost:8000/ws/linea/`). No hay HTTPS ni WSS. |
| Motor de visión | Proceso Python aparte (`python -m bfish_vision`). Envía las inferencias al backend por HTTP y publica el video anotado en MJPEG en `http://localhost:8001/stream.mjpg`. |
| Herramientas de prueba | pytest 9.2.0, pytest-django 4.14.0, coverage 7.18.0, Ruff 0.17.6. Flake8 y Locust no están instalados. |

---

## 2. Resultados de CP-01, CP-02 y CP-03

### Resumen

| Caso | Estado | Resultado clave |
|---|---|---|
| CP-01 Humo | Aprobado (con la adaptación indicada) | 4 de 4 servicios sanos a los 17,0 s; Dashboard HTTP 200 en 23,2 ms de promedio |
| CP-02 RBAC | Aprobado | Operario: HTTP 403 sin cambios. Supervisor: cambio guardado y fila n.º 33 en `auditoria_cambio` |
| CP-03 Lógica de descarte | Observado | Alerta y aviso por WebSocket en 100 de 100 lotes; escritura promedio 33,6 ms, pero 175 de 10.000 registros sobre 50 ms |
| Pruebas unitarias | Cumple la meta | Cobertura 92,78 % (SQLite) y 93,03 % (PostgreSQL), meta > 80 % |
| Linter (Ruff, reglas PEP 8) | Cumple | 0 errores |
| CP-05 Seguimiento (16/12/2026) | Observado | Conteo 210 de 210 (error 0,0 %, sin duplicados), pero 310 identificadores para 210 piezas |
| CP-06 Estrés (16/12/2026) | Observado | Latencia p95 175,3 ms, reportes ≤ 0,526 s, pérdida 0,499 %, VRAM 6,3 %; CPU máxima 91,2 % (24 s sobre 75 %) |

### CP-01 (Humo)

| Campo | Contenido |
|---|---|
| Fecha(s) de ejecución | 10/12/2026 (11:31) |
| Qué se hizo | El lanzador `scripts\pruebas\CP01_HUMO.cmd` detuvo los servicios del prototipo (contenedor `bfish-postgres`, backend Django y motor de visión), los volvió a iniciar y midió el tiempo hasta que cada uno respondió sano. Luego envió 30 solicitudes HTTP a `/login/` (página del Dashboard) y 30 a `/api/salud/` (que consulta PostgreSQL). El motor de visión usó la fuente sintética, sin cámara. |
| Criterio del informe | 100 % de los servicios operativos en 60 s o menos tras el arranque en frío, y el Dashboard responde 200 en menos de 200 ms |
| Resultado medido | Tiempo hasta servicio sano, desde el arranque: Docker 0,6 s; PostgreSQL *healthy* 4,8 s; backend (`/api/salud/` 200) 13,1 s; motor de visión (`/salud` 200) 17,0 s. 4 de 4 servicios (100 %) en 17,0 s. `/login/`: 30 de 30 respuestas HTTP 200; promedio 23,2 ms, percentil 95 42,0 ms, máximo 77,0 ms (la primera solicitud), 0 sobre 200 ms. `/api/salud/`: 30 de 30 HTTP 200; promedio 51,6 ms, p95 68,9 ms, máximo 71,6 ms, 0 sobre 200 ms. Todas las respuestas fueron por **HTTP** (no HTTPS). Arranque en frío del equipo o de Docker Desktop: **No medido**. |
| Estado | Aprobado, con la adaptación indicada |
| Causa / observación | No es un arranque en frío completo: Docker Desktop no se cerró porque tenía en marcha los dos contenedores de Matomo de otro proyecto. Se reiniciaron solo los servicios del prototipo. La política de reinicio real es `unless-stopped`, no `always` como dice el informe. |
| Evidencia | `CP-01/resumen_20261210_113058.json`, `CP-01/respuestas_http.csv`, `CP-01/docker_ps.txt`, `CP-01/salida_terminal_20261210_113058.txt`; capturas `capturas/cp01_contenedores.png`, `capturas/cp01_tiempos_arranque.png`, `capturas/cp01_respuestas_http.png` |

### CP-02 (RBAC)

| Campo | Contenido |
|---|---|
| Fecha(s) de ejecución | 10/12/2026: corrida 1 a las 11:38:24 y corrida 2 a las 11:45:41 |
| Qué se hizo | El comando `prueba_cp02` (lanzador `scripts\pruebas\CP02_CP03.cmd`) crea en la base de prueba `bfish_pruebas` un usuario Operario (`cp02_operario`) y uno Supervisor de Calidad (`cp02_supervisor`). Cada uno envía `POST /umbrales/` por HTTP con nuevos umbrales. Después se consulta la tabla `configuracion_umbral`, la tabla `auditoria_cambio` y la bitácora `backend/logs/auditoria.log`. |
| Criterio del informe | El Operario que intenta cambiar umbrales recibe 403; el Supervisor sí puede y el cambio queda en Auditoria_Cambio con id_usuario y marca de tiempo |
| Resultado medido | **Corrida 2 (válida, sobre una configuración previa):** Operario (id_usuario 1) → **HTTP 403**; la configuración siguió en id_config 1 (confianza 0,61, merma 2,5 %), sin cambios. Supervisor (id_usuario 2) → **HTTP 302** (redirección a `/umbrales/` tras guardar); se creó id_config 2 (confianza 0,62, merma 2,4 %). Registro de auditoría generado: `id_auditoria` 33, `fecha_hora` 2026-12-10 14:45:42.474470+00:00 (11:45:42 hora de Chile), `id_usuario` 2 (`cp02_supervisor`, rol Supervisor de Calidad), entidad `Configuracion_Umbral`, registro 2, acción `Modificar`, valor anterior `{"id_config": 1, "umbral_confianza": 0.61, "umbral_merma_pct": 2.5}`, valor nuevo `{"id_config": 2, "umbral_confianza": 0.62, "umbral_merma_pct": 2.4}`. La misma línea quedó en `auditoria.log` a las 11:45:42,481. **Corrida 1 (base recién creada):** Operario → HTTP 403, sin configuración creada; Supervisor → HTTP 302, se creó id_config 1 (0,61 / 2,5 %) y la fila de auditoría n.º 1 con acción `Crear`, id_usuario 2, 2026-12-10 14:38:25.462225+00:00. En la interfaz, el Operario ve la página "Esta función no está disponible para su perfil" y el servidor registra `GET /umbrales/ 403`. |
| Estado | Aprobado (las dos corridas cumplen) |
| Causa (si es Observado) | No aplica. Nota: el Supervisor recibe 302 y no 200 porque el formulario redirige después de guardar. |
| Evidencia | `CP-02/escenario_rbac.txt`, `CP-02/escenario_rbac.json`, `CP-02/salida_terminal.txt`, `CP-02/migraciones.txt` (corrida 2); `CP-02/corrida1/` (corrida 1); capturas `capturas/cp02_403_operario.png`, `capturas/cp02_auditoria.png`, `capturas/cp02_log_servidor_403.png` |

### CP-03 (Lógica de descarte)

Precondición del informe: umbral de merma crítica 2,0 % y mínimo de 20 filetes para evaluarla. Cada lote tiene 100 registros con 3 defectuosos en las posiciones 98, 99 y 100 (3,0 %). Con esa regla la alerta debe salir en el registro 99, cuando la merma llega a 2/99 = 2,02 %.

| Campo | Contenido |
|---|---|
| Fecha(s) de ejecución | 10/12/2026: seis corridas entre las 11:38 y las 12:47 (detalle abajo). La corrida de referencia es la n.º 6 (100 lotes, 12:37:09 a 12:47:09); la n.º 3 es la de un solo turno de 100 registros. |
| Qué se hizo | El comando `prueba_cp03` (lanzadores `CP02_CP03.cmd` y `CP03_LOTES.cmd`) abre un turno simulado en `bfish_pruebas`, envía cada registro sintético al mismo servicio de ingesta que usa el motor de visión (`services.procesar_inferencia`) y mide el tiempo de cada llamada. Al mismo tiempo escucha el grupo de Channels del Dashboard para comprobar que llega el evento `merma_critica`. Al final consulta la tabla `alerta` y la integridad referencial de la base. |
| Criterio del informe | Escritura de 50 ms o menos por registro, alerta en la tabla Alerta y notificación por WebSocket al Dashboard |
| Resultado medido | Ver las tablas siguientes. Corrida 6: promedio 33,587 ms, mínimo 23,356 ms, máximo 127,941 ms, percentil 95 44,338 ms; 175 de 10.000 registros sobre 50 ms (1,75 %). Alerta en 100 de 100 lotes (siempre en el registro 99) y evento en el Dashboard en 100 de 100 lotes. Corrida 3 (un turno de 100 registros): promedio 46,277 ms, mínimo 26,811 ms, máximo 140,487 ms, p95 82,668 ms; 24 de 100 registros sobre 50 ms; alerta n.º 63 a las 11:45:52,590 (2,02 % sobre 2,00 %) y evento recibido. |
| Estado | **Observado** |
| Causa (si es Observado) | La alerta y la notificación cumplen, pero no todos los registros se escriben en 50 ms o menos. Causa probable (BUG-01): cada registro ejecuta 20 consultas SQL si es conforme y 26 a 27 si es defectuoso, porque además de la escritura el servicio recalcula, dentro de la misma transacción, las estadísticas y el panel del turno que envía al Dashboard. A eso se suma PostgreSQL dentro de Docker Desktop en Windows. No se optimizó ni se repitió con cambios: queda a decisión del equipo. |
| Evidencia | `CP-03/resumen_lotes.json`, `CP-03/tiempos_escritura_lotes.csv`, `CP-03/salida_terminal_lotes.txt`, `CP-03/alerta_merma.txt`, `CP-03/integridad_referencial.txt`, `CP-03/salida_integridad.txt`, `CP-03/estado_ejecucion.txt` (corrida 6); `CP-03/resumen.json`, `CP-03/tiempos_escritura.csv`, `CP-03/salida_terminal.txt` (corrida 3); `CP-03/corrida1_umbral_2_5/`, `CP-03/corrida2_lotes_interrumpida/`, `CP-03/corrida3_lotes_interrumpida/` (corridas 1, 2, 4 y 5); `CP-03/consultas_por_registro.txt`; capturas `capturas/cp03_alerta_dashboard.png`, `capturas/cp03_alerta_y_auditoria_turno17.png`, `capturas/cp03_tiempos.png`, `capturas/cp03_tiempos_un_lote.png` |

**Todas las corridas de CP-03** (tiempo de escritura por registro, en ms):

| N.º | Hora (10/12/2026) | Tipo | Umbral de merma | Registros en el CSV | Lotes completos con alerta y evento | Promedio | Mínimo | Máximo | P95 | Sobre 50 ms | Situación |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 11:38 | 1 turno | 2,5 % | 100 | 1 de 1 (alerta en el registro 100, 3,00 %) | 46,616 | 26,182 | 132,456 | 81,658 | 24 | Precondición distinta del informe: el umbral 2,5 % quedó vigente tras CP-02 |
| 2 | 11:38 a 11:41 | 100 lotes | 2,5 % | 1.437 | 14 de 14 | 39,761 | 22,359 | 424,884 | 65,603 | 188 | Interrumpida en el lote 15 |
| 3 | 11:45 | 1 turno | 2,0 % | 100 | 1 de 1 (alerta en el registro 99) | 46,277 | 26,811 | 140,487 | 82,668 | 24 | Completa |
| 4 | 11:45 a 11:47 | 100 lotes | 2,0 % | 2.019 | 20 de 20 | 36,866 | 22,247 | 174,487 | 55,845 | 194 | Interrumpida en el lote 22: se cerró la ventana a las 11:47:59 |
| 5 | 12:04 a 12:33 | 100 lotes | 2,0 % | 3.409 | 34 de 34 | 480,970 | 21,749 | 1.443.569,688 | 113,584 | 1.920 | Interrumpida en el lote 35; un registro tardó 1.443,6 s porque el equipo se suspendió |
| 6 | 12:37 a 12:47 | 100 lotes | 2,0 % | 10.000 | 100 de 100 | 33,587 | 23,356 | 127,941 | 44,338 | 175 | Completa, en proceso oculto que impide la suspensión del equipo |

Notas de la tabla:

* Los valores de las corridas 1, 3 y 6 salen de `resumen.json` / `resumen_lotes.json`; los de las corridas 2, 4 y 5 y todos los mínimos se calcularon desde los CSV de tiempos.
* Corrida 5 sin el registro afectado por la suspensión: promedio 57,529 ms (3.408 registros).
* Corrida 4: el CSV guarda 2.019 registros, pero la bitácora muestra que el lote 21 alcanzó a cerrarse con 100 filetes y el lote 22 quedó abierto con 25; las últimas filas no alcanzaron a escribirse en el CSV.
* Corrida 6 por tipo de registro: 9.700 conformes, de los cuales 141 superan 50 ms; 300 defectuosos, de los cuales 34 superan 50 ms. Mediana 31,849 ms.

**Consultas a la base por registro** (medido con `CaptureQueriesContext` de Django sobre 30 registros, 10/12/2026 11:47): 20 consultas por registro conforme; 27 y 26 en los dos registros defectuosos. Fuente: `CP-03/consultas_por_registro.txt`, que incluye el SQL de un registro defectuoso.

**Alerta y notificación:**

* Corrida 6: primera alerta n.º 287, turno 75, a las 12:37:16,482 (2,02 % sobre 2,00 %); última, n.º 683, turno 174, a las 12:47:08,767. 100 líneas `MERMA_CRITICA` en `salida_terminal_lotes.txt`. La fila de la tabla `alerta` y el evento recibido del lote 1 están en `alerta_merma.txt`: `tipo_alerta` Merma, `valor_detectado` 2,02, `umbral_disparado` 2,00, `estado` Activa, `evento` `merma_critica`.
* Corrida 3: alerta n.º 63, turno 17, a las 11:45:52,590. En el Dashboard (`/turnos/17/`) el turno muestra la tarjeta "Merma crítica" y la alerta de 2,02 % sobre 2,00 % con hora 11:45:52 (capturas `cp03_alerta_dashboard.png` y `cp03_alerta_y_auditoria_turno17.png`).
* El aviso "al Dashboard" se comprobó escuchando el grupo de Channels que alimenta el WebSocket `/ws/linea/` del Dashboard, no con un navegador abierto durante la corrida.

**Integridad referencial** (después de la corrida 6, PostgreSQL `bfish_pruebas`): 0 registros huérfanos en las 14 relaciones revisadas (por ejemplo 17.251 filas de `registro_filete` y 684 de `alerta`) y 19 claves foráneas declaradas. Fuente: `CP-03/integridad_referencial.txt`.

### Pruebas unitarias y linter

| Ejecución | Fecha y hora | Base | Resultado | Cobertura | Evidencia |
|---|---|---|---|---|---|
| 1 | 10/12/2026 12:47 a 12:52 | SQLite en memoria | 167 pasadas, 1 fallida, 13 errores (BUG-02) | 84,07 % | `CP-02/pytest_cobertura_sqlite_con_bug.txt` |
| 2 (re-prueba de BUG-02) | 10/12/2026 14:31 a 14:36 | SQLite en memoria | 172 pasadas, 1 fallida (BUG-03) | 92,83 % | `CP-02/reprueba_bug02_1440/pytest_cobertura_sqlite.txt` |
| 2 (re-prueba de BUG-02) | 10/12/2026 14:36 a 14:43 | PostgreSQL 16 (`test_bfish_pruebas`) | 173 pasadas, 0 fallidas | 93,03 % | `CP-02/reprueba_bug02_1440/pytest_cobertura_postgres.txt` |
| 3 (re-prueba de BUG-03) | 10/12/2026 14:44 a 14:48 | SQLite en memoria | 173 pasadas, 0 fallidas | 92,78 % | `CP-02/pytest_cobertura_sqlite.txt` |
| 3 (re-prueba de BUG-03) | 10/12/2026 14:48 a 14:54 | PostgreSQL 16 (`test_bfish_pruebas`) | 173 pasadas, 0 fallidas | 93,03 % | `CP-02/pytest_cobertura_postgres.txt` |

Meta del informe: cobertura > 80 %. Se cumple en todas las ejecuciones; las fallas de las ejecuciones 1 y 2 están explicadas en el Bug Log.

Linter: se usó **Ruff 0.17.6** con las reglas de PEP 8 (`E`, `W`) más `F`, `I`, `N`, `B`, `UP`, `BLE` y `S` (configuración en `ruff.toml`, largo de línea 110). Flake8 no está instalado. Resultado: **0 errores** ("All checks passed!") en las tres ejecuciones (12:52, 14:43 y 14:54). Evidencia: `CP-02/ruff_pep8.txt` y `CP-02/reprueba_bug02_1440/ruff_pep8.txt`.

### Bug Log

Fuente: `bug_log.csv`.

| ID | Caso | Prioridad | Descripción breve | Estado |
|---|---|---|---|---|
| BUG-01 | CP-03 | P3 | 20 a 27 consultas SQL por registro; escritura sobre 50 ms en parte de los registros | Abierto, a decisión del equipo |
| BUG-02 | Pruebas unitarias | P3 | En SQLite un disparador bloqueaba el DELETE de `auditoria_cambio` que Django usa para limpiar entre pruebas | Corregido: los disparadores de solo inserción se crean solo en PostgreSQL. Re-prueba sin esas fallas |
| BUG-03 | Pruebas unitarias | P4 | Una prueba buscaba el texto "2.00", pero SQLite devuelve el umbral como "2" | Corregido en la prueba (sin tocar el prototipo). Re-prueba: 173 de 173 en SQLite y en PostgreSQL |
| BUG-04 | Motor de visión | P4 | Al cerrar el navegador que mira el video, el motor imprime la traza `ConnectionAbortedError` en su consola; sigue funcionando | Abierto (no afecta CP-01 a CP-03) |
| BUG-05 | CP-06 (script de prueba) | P4 | Al cerrar la ventana de CP-06 a mitad de la prueba, el backend y el motor que lanza el script siguen corriendo; se detuvieron con `DETENER_DEMO.cmd` | Abierto (no afecta una corrida completa) |

---

## 2b. Resultados de CP-05 y CP-06 (16/12/2026)

Se ejecutaron sin CP-04: ninguno de los dos usa sus resultados. CP-05 usa un video simulado y CP-06 usa ese mismo video. Criterios tomados de la versión de la tesis del 16/12/2026 (Tablas 37 y 38) y del plan de pruebas, adaptados a HTTP y WS sin TLS como el resto de los casos.

### CP-05 (Seguimiento con ByteTrack)

| Campo | Contenido |
|---|---|
| Fecha(s) de ejecución | 16/12/2026: corrida 1 a las 11:44 y corrida 2 a las 11:47 |
| Qué se hizo | `scripts\pruebas\CP05_TRACKING.cmd` generó con OpenCV un video de 1280x720 a 9 fps (2.293 fotogramas, 254,8 s) con 210 filetes que cruzan el encuadre a 0,5 m/s, separados 0,25 m, sobre fondo tipo cinta. Los filetes son recortes de la clase `filete` de las 142 imágenes de validación de LaksData (no de Bfish). Luego corrió `model.track(..., tracker="bytetrack.yaml", persist=True)` con `best.pt` en la GPU y contó los identificadores que cruzan una línea virtual en x = 640. La corrida 2 repitió todo y además guardó cada detección seguida (`pistas.csv`) para analizar los identificadores. |
| Criterio del informe | Un identificador único por pieza, sin conteos duplicados, y error de conteo menor a 1,0 % (\|contadas − reales\| / reales) |
| Resultado medido | Las dos corridas dieron lo mismo (mismo `conteo.csv` y mismo `sim.mp4`, MD5 `ce0d4a103f04e134c3fa1c3d8901752d`). **Conteo:** 210 de 210 piezas, error 0,0 %. Cada uno de los 210 cruces corresponde a una pieza distinta: 0 piezas contadas dos veces y 0 sin contar. **Identificadores:** ByteTrack creó 310 identificadores distintos, 100 más que piezas. 99 de esos 100 aparecen solo antes de la línea, cerca del borde de entrada (centro x mediano 91 px), duran de 2 a 4 fotogramas y tienen cajas angostas (mediana 80 px de ancho, contra 266 px de los identificadores que cruzan); el otro aparece solo después de la línea. Procesamiento en la GTX 1650: 32,4 s (70,8 fps) en la corrida 1 y 38,1 s (60,2 fps) en la corrida 2. |
| Estado | **Observado** |
| Causa (si es Observado) | El conteo cumple, pero no todas las piezas conservan un solo identificador durante todo el recorrido: 99 de 210 reciben un identificador breve mientras entran al encuadre, cuando solo se ve una parte del filete y la caja cambia mucho de un fotograma al siguiente (59,3 px por fotograma a 9 fps); después ByteTrack les asigna el identificador definitivo que cruza la línea. Si el equipo interpreta el criterio solo como "sin conteos duplicados en la línea", el caso quedaría Aprobado. |
| Evidencia | `CP-05/resultado.json`, `CP-05/conteo.csv`, `CP-05/pistas.csv`, `CP-05/video.json`, `CP-05/muestra.jpg`, `CP-05/salida_terminal.txt`, `CP-05/analisis_ids.py` y `analisis_ids.txt`; corrida 1 en `CP-05/corrida1/`. El video `sim.mp4` (21,7 MB) queda solo en el notebook y no se versiona; su MD5 está en `CP-05/corrida1/sim_mp4.md5`. Script generador: `scripts/pruebas/cp05_bytetrack.py`. |

### CP-06 (Estrés y rendimiento, KPI 2)

| Campo | Contenido |
|---|---|
| Fecha(s) de ejecución | 16/12/2026: corrida 1 de 11:50:14 a 11:56:27 (interrumpida a pedido del equipo) y corrida 2 de 20:16:51 a 20:47:17 |
| Qué se hizo | `scripts\pruebas\CP06_ESTRES_30MIN.cmd` levantó el backend (Daphne por HTTP/WS) sobre `bfish_pruebas` y el motor de visión con `best.pt`, que leyó `CP-05/sim.mp4` a 9 fps durante 30 min y envió cada filete al backend por HTTP. Abrió 5 sesiones concurrentes (2 supervisores y 3 operarios) que cargaron el Dashboard, recibieron los eventos por WebSocket y el video MJPEG, y los supervisores descargaron reportes PDF y CSV cada 2 min. Midió cada segundo la CPU del sistema, la VRAM y el uso de la GPU (nvidia-smi). |
| Criterio del informe | VRAM 80 % o menos y CPU 75 % o menos, sin errores de memoria CUDA; pérdida de fotogramas menor a 0,5 %; latencia lógica extremo a extremo menor a 1,0 s; descarga de reportes en menos de 3,0 s |
| Resultado medido | Corrida 2 (completa, 1.800,3 s): ver tabla siguiente. Corrida 1: interrumpida a los 6 minutos; sin resumen, no es resultado válido. |
| Estado | **Observado** |
| Causa (si es Observado) | Todos los criterios se cumplen salvo la CPU máxima: el promedio fue 28,8 % y el percentil 95, 58,7 %, pero 24 de 1.797 muestras (1,34 %) superaron 75 %, con un máximo de 91,2 %. 18 de ellas se concentran entre los segundos 709 y 744 de la prueba (20:28:40 a 20:29:15); en ese tramo la CPU del proceso del motor subió de 17 % a 83,2 % (20:29:05, según `telemetria_motor.csv`), y aun así el motor mantuvo 9 fps. La medición de CPU es de todo el equipo y no se registró el consumo de cada proceso, así que la causa del pico no quedó identificada. La pérdida de fotogramas (0,499 %) quedó muy cerca del límite de 0,5 %. |
| Evidencia | `CP-06/resumen.json`, `CP-06/monitoreo.csv`, `CP-06/latencias.csv`, `CP-06/reportes.csv`, `CP-06/sesiones.csv`, `CP-06/telemetria_motor.csv`, `CP-06/backend.log`, `CP-06/motor.log`, `CP-06/preparacion.txt`, `CP-06/salida_terminal.txt`, `CP-06/analisis_cpu.py` y `analisis_cpu.txt`; corrida 1 en `CP-06_corrida1_interrumpida/` con `NOTA_INTERRUPCION.txt`. Script de carga: `scripts/pruebas/cp06_estres.py`. |

**Mediciones de la corrida 2 de CP-06:**

| Medición | Resultado | Criterio | Cumple |
|---|---|---|---|
| VRAM | 259,4 MB de 4.096 MB (6,3 %) durante toda la prueba; GPU en uso 27,4 % promedio, 43,0 % máximo | 80 % o menos | Sí |
| CPU del sistema | Promedio 28,8 %, mediana 26,2 %, p95 58,7 %, máximo 91,2 %; 24 de 1.797 muestras sobre 75 % | 75 % o menos | No (máximo) |
| Errores de memoria CUDA | 0 (sin "out of memory", errores ni trazas en `backend.log` y `motor.log`) | Ninguno | Sí |
| Pérdida de fotogramas | 16.137 procesados de 16.218 esperados a 9 fps en 1.802 s: 0,499 %; 0 fallos de lectura; 8,97 fps promedio | Menor a 0,5 % | Sí |
| Latencia lógica (captura del fotograma → llegada del evento por WebSocket a cada sesión) | 7.385 mediciones (1.477 por sesión): promedio 130,9 ms, mediana 127,2 ms, p95 175,3 ms, máximo 860,5 ms, mínimo 75,0 ms; 0 sobre 1.000 ms | Menor a 1,0 s | Sí |
| Descarga de reportes | 60 descargas (30 PDF y 30 CSV), 60 con HTTP 200; promedio 0,238 s, máximo 0,526 s; 0 sobre 3,0 s | Menor a 3,0 s | Sí |
| Sesiones concurrentes | 5 de 5 cargaron el Dashboard con HTTP 200 (0,061 a 0,144 s) y recibieron los 1.477 eventos | 5 sesiones | Sí |
| Inferencia del motor | Promedio 37,5 ms, máximo 102,7 ms por fotograma | 300 ms o menos (referencia del informe) | Sí |

Notas de CP-06:

* La latencia se midió sobre los eventos `filete` (uno por pieza), que recorren el mismo camino que una alerta: motor → HTTP → backend → Channels → WebSocket. No hubo eventos de defecto porque el modelo no detectó defectos en el video (0 defectuosos), así que no se midió la latencia de una alerta de defecto propiamente tal.
* Se midió en un cliente de prueba (Python), no en un navegador: no incluye el tiempo de dibujo de la alerta en pantalla.
* Las 5 conexiones WebSocket terminaron con código 1006 al final, cuando el script detuvo el backend; durante la prueba recibieron todos los eventos.
* Base de datos: 1.478 filetes registrados en el turno 176; la telemetría del motor indica 1.477 emitidos en su última línea, escrita poco antes del cierre.
* La CPU se midió con psutil para todo el sistema (no con `docker stats`, porque Django y el motor corren fuera de Docker). En el equipo solo corría el contenedor `bfish-postgres`.
* Sin HTTPS/WSS, como en CP-01 a CP-03.

---

## 3. Auditoría del dataset (Paso 1 del prompt CP-04)

Fuente: `CP-04/AUDITORIA_PASO1.md` (10/12/2026, solo lectura; no se evaluó ni se reentrenó). El dataset usado es `datasets/laksdata_yolo`, generado desde el dataset público **LaksData** (planta Lerøy, Noruega, y laboratorio NMBU). **No hay imágenes tomadas en Procesadora Bfish.**

| Partición | Imágenes | Aumentadas | Imágenes con hematoma | Instancias de hematoma | Imágenes conformes |
|---|---|---|---|---|---|
| train | 776 (566 Lerøy, 60 laboratorio NMBU, 150 con hematoma sintético) | 150 (hematomas sintéticos) | 158 (150 sintéticas, 8 reales) | 307 | 604 |
| valid (`val`) | 142 (Lerøy) | 0 | 3 | 3 | 136 |
| test | 0: no existe | No aplica | No aplica | No aplica | No aplica |

Además del aumento guardado en disco (las 150 imágenes sintéticas), Ultralytics aplica aumento en línea durante el entrenamiento, que no queda como imágenes. Imágenes originales en total: 768 (626 en train y 142 en val).

| Tema | Valor |
|---|---|
| `nc` del data.yaml | El archivo no tiene la clave `nc`; `names` define 5 clases, por lo que nc = 5 |
| `names` del data.yaml | 0 filete, 1 hematoma, 2 espina, 3 anomalia_corte, 4 descoloracion |
| `model.names` de best.pt | filete, hematoma, espina, anomalia_corte, descoloracion (coincide con el data.yaml) |
| Otras clases por partición | descoloracion: 13 imágenes / 13 instancias en train y 3 / 3 en val. espina y anomalia_corte: 0 ejemplos en train y en val (el modelo no puede detectarlas) |
| Cómo se etiquetan los conformes | No como fondo ni como clase "conforme": cada filete lleva una caja de la clase `filete` (0), y un conforme es una imagen que solo tiene esa caja, sin defectos. Hay 1 archivo de etiquetas vacío en train (fondo) y 0 imágenes sin archivo de etiquetas |
| Fuga de datos por hash MD5 | 0 imágenes repetidas entre train y val, y 0 dentro de cada partición |
| Fuga de datos por nombre base | No hay sufijos `.rf.` de Roboflow; 0 nombres base repetidos entre particiones. No se puede descartar fuga por similitud (fotos distintas del mismo filete), porque la partición fue por imagen al azar (80/20) y no por lote |
| Entrenamiento (`args.yaml`) | Modelo base `yolov8n.pt`, 60 épocas, imgsz 640, batch 8, patience 30, seed 42, optimizador auto; corrida `filetes-2`, duración registrada 1.527,6 s |
| Fecha de best.pt | 04/12/2026 02:21 (fecha guardada en el checkpoint); 6.497.443 bytes; Ultralytics 8.4.226 |
| Caso según el prompt | **Caso B**: no hay partición test. También hay un problema cercano al caso C: espina y anomalía de corte no tienen ejemplos y las imágenes no son de Bfish |

CP-04 está **No ejecutado**: el equipo lo postergó. Una evaluación accidental sobre val del 10/12/2026 a las 12:36 quedó guardada en `CP-04/ejecucion_accidental_20261210_1236/`, pero **no es evidencia válida del KPI 1** (val se usó para elegir best.pt, y esa corrida usó iou 0,5).

---

## 4. Licencia AGPL-3.0

El prompt de licencia no estaba disponible, así que esa revisión completa no se hizo. Lo que sí se revisó en el código el 10/12/2026:

* **Dependencia de Ultralytics:** `vision/requirements.txt` exige `ultralytics>=8.3,<9` (instalada 8.4.226). Ultralytics se publica bajo AGPL-3.0. Se importa en 5 archivos: `vision/bfish_vision/detectores.py`, `vision/entrenamiento/entrenar.py`, `vision/entrenamiento/evaluar.py`, `scripts/pruebas/cp04_yolo.py` y `scripts/pruebas/cp05_bytetrack.py`. Los pesos `best.pt` se entrenaron con Ultralytics.
* **Archivo LICENSE:** no existe en el repositorio, y GitHub no le asigna licencia.
* **Avisos de licencia:** no hay avisos de AGPL ni de otra licencia en el código ni en el README. Solo hay dos menciones: la tipografía Barlow (SIL Open Font License) en `scripts/descargar_estaticos.py`, y una nota en `docs/laksdata.md` que pide verificar la licencia de LaksData en DataverseNO.
* **Visibilidad:** el repositorio `AgathaSDB/BfishPrototipo` es **público** en GitHub.
* **Qué habría que revisar:** si se mantiene Ultralytics, el equipo debe decidir cómo cumplir la AGPL-3.0: agregar un LICENSE compatible, avisos de licencia y acceso al código para quienes usen el sistema por red, u optar por la licencia empresarial de Ultralytics. También falta confirmar la licencia de LaksData. Esto no es una revisión legal: es solo lo que se encontró en el código, para que el equipo lo evalúe.

---

## 5. Capturas para el anexo

Carpeta `capturas/` dentro de `evidencias.zip`. Todas son PNG.

| Archivo | Qué muestra | Cuándo y cómo se tomó |
|---|---|---|
| `cp01_contenedores.png` | Consola del lanzador de la demo: contenedor `bfish-postgres` *Running*, "PostgreSQL 16 listo en 127.0.0.1:5432", motor de base de datos PostgreSQL 16.16 y conteo de filas | 10/12/2026 14:47, al iniciar la demo con `PRUEBA_VIDEO.cmd`. **No es del momento de CP-01** (11:31); de CP-01 solo hay salida de texto (`CP-01/docker_ps.txt` y `salida_terminal_20261210_113058.txt`). No se pudo capturar la ventana de Docker Desktop |
| `cp02_403_operario.png` | Página "Esta función no está disponible para su perfil" que ve `cp02_operario` al abrir `/umbrales/` | 10/12/2026 14:33, servidor sobre `bfish_pruebas` (`SERVIDOR_PRUEBAS.cmd`), navegador integrado de Claude |
| `cp02_auditoria.png` | Página Umbrales de `cp02_supervisor`: historial de ajustes de la tabla Auditoria_Cambio (Crear n.º 1 a las 11:38:25, Modificar n.º 2 a las 11:45:42 y Modificar n.º 3 de CP-03 a las 11:45:45) | 10/12/2026 14:33, igual que la anterior |
| `cp03_alerta_dashboard.png` | Detalle del turno 17 (corrida 3 de CP-03) con la tarjeta "Merma crítica" (3,0 %, 100 filetes, 3 defectuosos) | 10/12/2026 14:34, igual que la anterior. Es la vista del turno, no la pantalla de monitoreo en vivo durante la corrida |
| `cp03_tiempos.png` | Histograma de los 10.000 tiempos de escritura de la corrida 6, con la línea de 50 ms | Gráfico generado desde `CP-03/tiempos_escritura_lotes.csv` |
| `dashboard_general.png` | Pantalla de monitoreo con la demo funcionando: cámara conectada, 14,9 FPS, alerta de merma crítica y aviso "Retirar pieza" de un hematoma con confianza 84 % | 10/12/2026 14:47, demo con video de prueba y YOLOv8 sobre la base de demostración `bfish`. **El recuadro de video aparece negro** ("Sin video del motor de visión") porque el navegador integrado de Claude no cargó el video de `localhost:8001`; el video sí funcionaba (ver `motor_vision_stream.png`). Si se necesita la pantalla con video, hay que repetir la captura desde Firefox o Chrome |

Capturas adicionales: `cp01_tiempos_arranque.png` y `cp01_respuestas_http.png` (gráficos de CP-01), `cp02_log_servidor_403.png` (consola del servidor con `GET /umbrales/ 403`), `cp03_alerta_y_auditoria_turno17.png` (alerta de 2,02 % y cambios auditados del turno 17), `cp03_tiempos_un_lote.png` (tiempo de cada registro de la corrida 3), `motor_vision_stream.png` (video del motor con detecciones de hematoma, 14,8 FPS, inferencia 32 ms) y `motor_vision_log_desconexion.png` (traza de BUG-04).

---

## 6. Pendientes

* **HTTPS/WSS y Nginx no configurados.** Todo funciona por HTTP y WS sin cifrar en `localhost`. Para cumplir el informe haría falta instalar Nginx (o usar el `docker-compose.yml` completo) con un certificado, y repetir CP-01 a CP-03.
* **Arranque en frío de CP-01 no medido.** Habría que repetir CP-01 con los contenedores de Matomo detenidos, para que Docker Desktop arranque desde cero, o después de reiniciar el equipo.
* **Solo PostgreSQL corre en Docker.** El informe describe todos los servicios en contenedores con `restart: always`; el prototipo usa `unless-stopped` y Django y el motor fuera de Docker. Ajustar el informe o configurar GPU en Docker (`docker-compose.gpu.yml`).
* **CP-03 Observado por el tiempo de escritura (BUG-01).** Para resolverlo: calcular el panel del turno fuera de la transacción de escritura y reutilizar la configuración leída; luego repetir CP-03 y entregar las dos corridas.
* **CP-04 no ejecutado.** No hay partición test, no hay imágenes de Bfish y espina y anomalía de corte no tienen ejemplos. Se necesitan imágenes propias etiquetadas (el informe pide 100, 20 por categoría) o que el equipo decida cómo adaptar el caso.
* **CP-05 y CP-06 Observados** (16/12/2026). CP-05: identificadores breves al entrar al encuadre; se podría probar a subir `track_buffer` o bajar `new_track_thresh` en `bytetrack.yaml` y repetir. CP-06: picos de CPU sobre 75 % durante unos 35 s; para precisar la causa habría que registrar la CPU por proceso y repetir.
* **CP-07 pendiente**, según el cronograma del equipo.
* **Licencia AGPL-3.0 sin resolver**: falta LICENSE y avisos en un repositorio público que usa Ultralytics.
* **Captura `dashboard_general.png` sin video** en el recuadro: repetir desde un navegador común si se quiere el video en la imagen.
* **Advertencia menor en las pruebas unitarias sobre PostgreSQL:** al terminar, pytest no pudo borrar la base temporal `test_bfish_pruebas` porque había otra sesión abierta (aparece en `CP-02/reprueba_bug02_1440/pytest_cobertura_postgres.txt` y en `CP-02/pytest_cobertura_postgres.txt`). No afecta los resultados; la siguiente ejecución la recrea.
