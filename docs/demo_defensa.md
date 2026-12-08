# Guía de demostración para la defensa

Prototipo del Sistema Automatizado de Control de Calidad de Procesadora Bfish. Esta guía ordena la
demostración según el informe (procesos BPMN, casos de uso, KPI y plan de pruebas) e indica dónde se ve
cada requisito en el prototipo.

## 1. Antes de la defensa

1. Conecte el notebook y el teléfono a la misma red WiFi y abra **DroidCam** en el teléfono.
2. En la carpeta del proyecto, haga doble clic en `scripts\windows\DEMO_TELEFONO.cmd` (o
   `DEMO_WEBCAM.cmd` si va a usar la webcam). Se abren dos ventanas (backend y motor de visión) y el navegador.
3. Tenga a mano filetes o fotos de filetes (en papel o en otra pantalla), con y sin defectos visibles.
   Sin cámara, `scripts\windows\PRUEBA_VIDEO.cmd` muestra el sistema con un video corto de filetes.
4. Opcional, para mostrar reportes con historia: `python manage.py poblar_demo --turnos 20` en `backend`.

Usuarios de prueba (contraseña `Bfish2026!`): `operario`, `supervisor`, `admin`.

## 2. Guion sugerido (15 minutos)

| Paso | Qué hacer | Qué se demuestra (informe) |
|---|---|---|
| 1 | Ingresar como `supervisor`. | Inicio de sesión, RBAC (ISO 27001 A.5.15 / A.8.2), contraseñas PBKDF2 (A.8.5). |
| 2 | En «Turno», elegir **Turno A**, marcar la verificación óptica y abrir el turno. | Proceso 1: apertura del lote/turno (Lote_Turno). |
| 3 | Mostrar el video en vivo con las cajas de YOLOv8 y la franja de estado («Línea lista»). | Caso de uso Ver Streaming; YOLOv8 + ByteTrack; captura en RAM con OpenCV. |
| 4 | Poner un filete con defecto frente a la cámara 1–2 s. | Proceso 2: inferencia → Registro_Filete con `confianza_yolo` → **alerta visual «Retirar pieza»** con la foto, la cuenta regresiva de 3 s y la latencia (KPI 2 < 1 s). |
| 5 | Presionar **«Pieza retirada»**. | Segregación manual; tiempo de reacción del operario (UAT ≤ 2,0 s). |
| 6 | Mostrar la **galería «Evidencia de defectos»** y abrir una imagen. | Trazabilidad e información documentada (ISO 9001 cl. 7.5 y 8.7). |
| 7 | Mostrar un filete sin defectos y retirarlo de la imagen. | Pieza conforme: se cuenta una sola vez al salir (error de conteo < 1 %). |
| 7b | Bajar a «Indicadores del turno» y abrir «¿Cómo se calcula?» en una tarjeta. | KPI 2, 3 y 4 y la prueba UAT explicados con su meta y su fórmula. |
| 8 | Cambiar de cámara en el panel «Cámara» (teléfono ↔ webcam). | Continuidad operativa: cambio en vivo y reconexión cada 3 s. |
| 9 | En **Umbrales**, bajar la confianza mínima (p. ej. 0,40) y guardar. | Caso de uso Ajustar Umbrales; auditoría con usuario y hora (A.8.15). |
| 10 | En Umbrales, fijar «Filetes mínimos para evaluar merma» en 5 (en planta son 20) y pasar 5 piezas con al menos un defecto. | Proceso 3: **alerta de merma crítica** y registro de la medida correctiva (normalizar o detener y enviar a reproceso). |
| 11 | En **Reportes**, mostrar «Merma por turno» y «Precisión del modelo» (KPI 1); luego abrir un turno → **trazabilidad del turno** con la evolución de la merma. | Caso de uso Consultar Reportes: indicadores (merma, retiro, reacción, latencia p95, disponibilidad), evidencias y bitácora. |
| 12 | Exportar **PDF** y **CSV**. | Reportes en < 3 s (prueba de estrés). |
| 13 | Ingresar como `operario` y mostrar que no ve Umbrales, Reportes ni Usuarios. | Herencia de roles y bloqueo de accesos no autorizados. |
| 14 | Ingresar como `admin` → **Usuarios**: crear o desactivar una cuenta. | Caso de uso Gestionar Usuarios. |
| 15 | Cerrar DroidCam en el teléfono y volver a abrirlo. | Resiliencia: «Cámara desconectada», alerta de falla de cámara, reintentos cada 3 s y reconexión automática. Si se cierra el motor, el Dashboard avisa «Motor de visión sin respuesta». |

## 3. Requisitos del informe y dónde verlos

| Requisito del informe | Dónde está en el prototipo |
|---|---|
| 4 entidades del Anexo 5 (Usuario_Roles, Lote_Turno, Registro_Filete, Alerta) | `backend/calidad/models.py`; prueba `test_tablas_respetan_el_diccionario_de_datos` |
| Alerta visual de retiro y alerta de merma > 2 % | Dashboard (`dashboard.js`), `services.procesar_inferencia` y `evaluar_merma` |
| Medida correctiva y cierre auditado (Proceso 3) | Panel «Desviaciones pendientes», tabla `medida_correctiva`, `logs/auditoria.log` |
| KPI 1 (mAP, recall) | `vision/entrenamiento/evaluar.py` (matriz de confusión y curvas P-R de Ultralytics) |
| KPI 2 (latencia < 1 s) | Chip «Latencia» del Dashboard, `seguimiento_defecto.latencia_ms`, `logs/latencias.csv`, p95 por turno |
| KPI 3 (disponibilidad ≥ 98,5 %) | Tabla `disponibilidad_turno` (latidos del motor) y trazabilidad del turno |
| KPI 4 (merma < 2 %) | Medidor de merma del Dashboard y reportes por turno |
| Prueba de humo (HTTP 200 < 200 ms) | `GET /api/salud/` |
| Caja blanca (cobertura > 80 %, PEP 8) | GitHub Actions: pytest contra PostgreSQL 16 y Ruff |
| Prueba de estrés (telemetría CSV, reportes < 3 s) | `vision\logs\telemetria.csv` (FPS, inferencia, CPU, RAM, GPU por segundo) |
| UAT (retiro ≥ 90 %, reacción ≤ 2,0 s) | Botón «Pieza retirada»; indicadores en la trazabilidad del turno y en los reportes |
| Resiliencia (reconexión 3 s, buffer JSON, polling 1 s) | `fuentes.py`, `ingesta.py`, `dashboard.js` |
| ISO 27001: sesiones que expiran, HTTPS, respaldo cifrado | `settings.py`, `nginx/`, `scripts/respaldo_bd.sh` (incluye evidencias) |

## 4. Si algo falla durante la demo

* **El teléfono no conecta:** elija «Webcam del computador» en el panel «Cámara»; el cambio es inmediato.
* **El modelo marca el defecto en amarillo («posible …») y no lo cuenta:** su confianza está bajo el umbral;
  bájelo en Umbrales (p. ej. 0,40) o acerque e ilumine mejor el filete.
* **No aparece el video en el Dashboard:** abra `http://localhost:8001/stream.mjpg` para comprobar el motor.
* **No se cuentan piezas:** verifique que haya un turno abierto (sin turno, el sistema no registra filetes).
