# Paso 0: reconocimiento del prototipo

Fecha: 10-12-2026. Ejecutado por: Claude (asistente), para validación de Agatha Díaz (Líder QA).
Fuentes revisadas: informe actualizado (TIHI84_Plantilla_Unificada_Proyecto_Titulo_U1_U2_Prueba.docx), repositorio AgathaSDB/BfishPrototipo (rama main) y carpeta C:\Users\agath\BfishPrototipo del notebook.

## 1. Revisión del repositorio

| Elemento | Dónde está | Qué se encontró |
|---|---|---|
| docker-compose.yml | raíz | Servicios: certificados (TLS autofirmado), db (postgres:16-alpine), redis (7-alpine), web (Django 5.2 + Daphne), ingesta (socket TCP 9500), vision (perfil opcional, GPU con docker-compose.gpu.yml) y nginx (1.27, puertos 80 y 443). Todos con `restart: always`. Healthcheck solo en db, redis y web; ingesta, vision y nginx no tienen healthcheck. |
| Modelos | backend/calidad/models.py | Tablas: usuario_roles, lote_turno, registro_filete, alerta, medida_correctiva, configuracion_sistema, seguimiento_defecto y disponibilidad_turno. |
| URLs y vistas | backend/calidad/urls.py, views.py, api.py | Vistas web con formularios: abrir y cerrar turno, umbrales, medidas correctivas, reportes PDF/CSV, usuarios, cámara. API REST (DRF): /api/salud/, /api/ingesta/, /api/estado/, /api/latencia/, /api/retiro/, /api/sesion/. |
| Consumer de Channels | backend/calidad/consumers.py, routing.py | `LineaPrimariaConsumer` en `/ws/linea/` (WSS a través de Nginx en Docker; WS en la demo local). |
| Inferencia y seguimiento | vision/bfish_vision/ | detectores.py (YOLOv8 con `model.track` y ByteTrack), agregador.py (una decisión por filete), fuentes.py (cámara, archivo, sintética), emisor.py (TCP o HTTP), streaming.py (MJPEG :8001). |
| data.yaml | datasets\laksdata_yolo\data.yaml (notebook, fuera de GitHub) | Solo `train` y `val`. Clases: 0 filete, 1 hematoma, 2 espina, 3 anomalia_corte, 4 descoloracion. No existe `test`. |
| Pesos | vision\modelos\best.pt (notebook, fuera de GitHub) | YOLOv8n entrenado con LaksData más 150 imágenes con hematomas sintéticos. También best_sin_aumento.pt. |

## 2. Correspondencia informe / código

| Nombre en el informe | Nombre real en el código | Observación |
|---|---|---|
| Entidad Rol | No existe como tabla. Campo `rol` en `usuario_roles` (valores OPERARIO, SUPERVISOR, ADMINISTRADOR) | Ver diferencia D1 |
| Entidad Usuario | Tabla `usuario_roles` (modelo `UsuarioRoles`) | Ver D2 |
| Entidad Configuracion_Umbral | Tabla `configuracion_sistema` (modelo `ConfiguracionSistema`, un solo registro) | Ver D3 |
| Entidad Lote_Turno | Tabla `lote_turno` (modelo `LoteTurno`) | Ver D4 |
| Entidad Registro_Filete | Tabla `registro_filete` (modelo `RegistroFilete`) | Ver D5 |
| Entidad Alerta | Tabla `alerta` (modelo `Alerta`) | Ver D6 |
| Entidad Medida_Correctiva | Tabla `medida_correctiva` (modelo `MedidaCorrectiva`) | Ver D7 |
| Entidad Auditoria_Cambio | No existe como tabla. Los cambios de umbral quedan como `Alerta` tipo "Ajuste de Umbral" y en `backend\logs\auditoria.log` | Ver D8 |
| Interfaz I_Ingesta_Inferencias | Socket TCP 9500 (`manage.py ingesta_tcp`) y alternativa HTTP `/api/ingesta/` (usada por la demo en Windows) | JSON con token |
| Interfaz I_Alertas_TiempoReal | WebSocket `/ws/linea/` (`LineaPrimariaConsumer`) con respaldo por consulta `/api/estado/` | WSS solo detrás de Nginx |
| Interfaz I_Gestion_REST | Vistas web de Django (formularios) más los endpoints REST listados arriba | Ver D10 |
| Interfaz I_Monitoreo_Video | MJPEG `http://<motor>:8001/stream.mjpg`; en Docker, `https://<servidor>/stream/` con sesión | |
| Rol Operario | `Rol.OPERARIO` | |
| Rol Supervisor de Calidad | `Rol.SUPERVISOR` | |
| Rol Administrador | `Rol.ADMINISTRADOR` | |
| Endpoint para ajustar umbrales (CU-07) | `POST /umbrales/` (vista `umbrales`, decorador `supervisor_requerido`) | Responde 403 a un Operario |
| Endpoint para medidas correctivas (CU-08) | `POST /alertas/<id_alerta>/medida/` | |
| Endpoint de reportes (CU-14) | `GET /reportes/?formato=pdf` y `?formato=csv`, `GET /turnos/<id>/filetes.csv` | |
| Endpoint de usuarios (Administrador) | `/usuarios/`, `/usuarios/nuevo/`, `/usuarios/<id>/` | |

## 3. Diferencias informe/prototipo

| ID | Tema | Informe | Prototipo |
|---|---|---|---|
| D1 | Rol | Tabla Rol (id_rol, nombre_rol, descripcion) | Campo `rol` dentro de `usuario_roles`; no hay tabla ni FK id_rol |
| D2 | Usuario | id_rol FK, nombre_completo, password_hash, activo, fecha_creacion TIMESTAMPTZ | Sin id_rol ni nombre_completo; fecha_creacion es DATE |
| D3 | Configuracion_Umbral | Historial de configuraciones con id_config, id_usuario, vigente_desde y vigente | Un solo registro editable (`configuracion_sistema`) con umbral_confianza, umbral_merma y min_filetes_merma; guarda solo el último usuario y fecha |
| D4 | Lote_Turno | id_config FK, codigo_lote, estado, merma_balanza_kg; total_filetes derivado (no se almacena) | Sin id_config, codigo_lote, estado ni merma_balanza_kg; total_filetes se almacena; nombre_turno solo "Turno A" o "Turno B" |
| D5 | Registro_Filete | id_track con UNIQUE(id_turno, id_track); confianza NUMERIC(4,3); clases "Espina o agalla", "Anomalía de corte", "Descoloración" | Sin id_track (la deduplicación la hace el motor, una decisión por track); confianza FLOAT; clases "Espina", "Anomalia de corte", "Descoloracion" |
| D6 | Alerta | id_filete FK (nulo en Merma), tipo Defecto o Merma, valor_detectado, umbral_disparado (umbral vigente), estado Activa/Atendida/Cerrada | Sin id_filete (el vínculo está en `seguimiento_defecto`), sin valor_detectado ni estado; tipos "Defecto Unitario", "Merma Critica", "Ajuste de Umbral" y "Falla de Camara"; `umbral_disparado` guarda el valor detectado (confianza o tasa), no el umbral |
| D7 | Medida_Correctiva | causa, accion_aplicada, resultado (Normalizada o Línea detenida), fecha_registro; cierra la alerta | decision (Normalizada o Detención) y descripcion; la alerta no cambia de estado (no hay estado) |
| D8 | Auditoria_Cambio | Tabla solo inserción con entidad_afectada, id_registro, accion, valor_anterior, valor_nuevo (JSONB), id_usuario y fecha_hora | No existe. Umbrales: fila en `alerta` (usuario y hora, sin valores anteriores) más línea en auditoria.log con valor anterior y nuevo. Cambios de usuarios: no se auditan |
| D9 | Tablas extra | No están en el informe | `seguimiento_defecto` (evidencia, latencia, retiro) y `disponibilidad_turno` (KPI 3) |
| D10 | I_Gestion_REST | API REST para autenticación, turnos, umbrales, medidas, usuarios y reportes | Esas funciones son vistas web con formularios (sesión y CSRF), no endpoints JSON. Solo salud, ingesta, estado, latencia, retiro y sesión son REST |
| D11 | Permisos | Parámetros técnicos solo para Administrador (Tabla 4); calibración óptica (CU-09) por Administrador | El cambio de cámara está habilitado también para Operario y Supervisor; la verificación óptica la confirma el Supervisor al abrir turno |
| D12 | Infraestructura | Ubuntu Server 24.04, Docker, Nginx HTTPS/TLS y WSS, PostgreSQL 16 | El notebook de pruebas es Windows con Python 3.12.10 en entorno virtual, SQLite, Daphne por HTTP en localhost:8000, sin Nginx ni TLS. El docker-compose.yml existe pero no se ha levantado en un equipo real |
| D13 | Dataset | 600 imágenes originales de Bfish, 400/100/100 por lotes, prueba estratificada de 20 por categoría, aumento 2x en Roboflow | No hay imágenes de Bfish en el proyecto. El modelo usa el dataset público LaksData (Noruega): 626 reales + 150 con hematomas sintéticos en entrenamiento, 142 en validación, sin conjunto de prueba (ver sección 4) |
| D14 | Clases del modelo | 4 defectos más piezas conformes | 5 clases: "filete" (la pieza) y 4 defectos; espina y anomalía de corte tienen 0 ejemplos |
| D15 | Alerta acumulativa | Se emite al superar 2,0 % | Se emite al superar 2,0 % y además exige un mínimo de 20 filetes en el turno (`min_filetes_merma`) |
| D16 | Cámara | 9 fps nominales | La webcam entrega 30 fps y el teléfono hasta 30; los 9 fps se pueden simular con un video |
| D17 | Dashboard | Bootstrap 5.3 y Chart.js | Bootstrap 5.3 y gráficos SVG propios (Chart.js se eliminó el 08-12) |

## 4. Integridad del conjunto de prueba

| Verificación | Resultado | Cumple |
|---|---|---|
| Existe un split `test` en data.yaml | No: data.yaml solo define `train` y `val` | No |
| 100 imágenes, 20 por categoría | No hay conjunto de prueba. El conjunto `val` tiene 142 imágenes: 142 con filete, 3 con hematoma, 3 con descoloración, 0 con espina, 0 con anomalía de corte | No |
| Ninguna imagen aumentada en prueba | No aplica (no hay prueba). En `val` hay 0 imágenes sintéticas; las 150 sintéticas están solo en `train` | No aplica |
| Sin lotes ni fotogramas consecutivos compartidos con entrenamiento o validación | No verificable: la partición de LaksData se hizo por imagen (semilla 42), respetando el split de los autores solo en las fotos con manchas. LaksData no entrega un identificador de lote o de pieza, por lo que no se puede descartar que un mismo filete aparezca en train y val | No verificable |
| Origen de las imágenes | Dataset público LaksData, no Bfish | No |

Conclusión: el CP-04 no se puede ejecutar como lo especifica el informe (100 imágenes originales de Bfish, 20 por categoría) mientras no exista ese conjunto.

## 5. Entorno observado (parcial)

Python 3.12.10 (entorno virtual), Django 5.2.19, Django REST Framework 3.16.1, Channels 4.3.2, Daphne 4.2.3, OpenCV 5.1.0, Ultralytics 8.4.226, PyTorch 2.6.0 con CUDA 12.4, coverage 7.18.0, Ruff 0.17.6, pytest 9.2.0. GPU NVIDIA GeForce GTX 1650 (según los registros de entrenamiento del 04-12). Locust y Flake8 no están instalados. Falta registrar sistema operativo, CPU, RAM y versión de Docker con `scripts\pruebas\ENTORNO.cmd`.

## 6. Estructura de evidencias creada

```
evidencias/
  CP-01/ ... CP-07/
  entorno/
  paso0/PASO0_reconocimiento.md
  registro_pruebas.csv
  bug_log.csv
```
