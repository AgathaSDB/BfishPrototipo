# Adaptación de los casos de prueba al entorno del prototipo

Fecha: 10-12-2026. Decisión del equipo: las pruebas CP-01 a CP-07 se ejecutan sin Ubuntu Server, sin Nginx y sin HTTPS/TLS. El entorno de prueba es el notebook del equipo:

* Windows con Docker Desktop, que levanta PostgreSQL 16 en el contenedor `bfish-postgres` (`docker-compose.bd.yml`).
* Backend Django 5.2 (servidor ASGI Daphne) en `http://localhost:8000`, con WebSocket sin cifrar (WS).
* Motor de visión (YOLOv8 + ByteTrack, GPU del notebook) con streaming MJPEG en `http://localhost:8001`, que envía las inferencias al backend por HTTP.

Los umbrales numéricos de la Tabla 38 se mantienen. Solo cambia el medio: donde el informe dice HTTPS se mide HTTP y donde dice WSS se mide WS. Esta diferencia se declara en la sección "Diferencias informe/prototipo" de los resultados.

| Caso | Informe (Tabla 38) | Cómo se ejecuta en el prototipo | Criterio que se aplica |
|---|---|---|---|
| CP-01 Humo | Arranque en frío de contenedores (inferencia, Django, Nginx HTTPS/TLS, PostgreSQL) tras reiniciar Ubuntu Server | `scripts\pruebas\CP01_HUMO.cmd`: detiene demo, contenedor y Docker Desktop; cronometra el arranque de Docker, PostgreSQL (healthy), Django (`/api/salud/` 200) y motor de visión (`/salud` 200); mide 30 solicitudes a `/login/` y 30 a `/api/salud/` | 100 % de servicios saludables en 60 s o menos desde que se inicia Docker Desktop, y respuesta HTTP 200 del Dashboard en menos de 200 ms |
| CP-02 RBAC | Operario vs Supervisor sobre HTTPS/TLS | Comando `prueba_cp02` contra PostgreSQL del notebook, por HTTP | Operario recibe 403 y no cambia nada; Supervisor persiste el cambio y queda fila en `auditoria_cambio` con id_usuario y fecha_hora |
| CP-03 Descarte | 100 registros, 3 defectuosos, notificación WSS | Comando `prueba_cp03` (mismo servicio de ingesta), escuchando el canal del Dashboard (WS) | Escritura ≤ 50 ms por registro, alerta de merma en `alerta` y evento en el canal del Dashboard |
| CP-04 Detección | 100 imágenes Bfish estratificadas | `scripts\pruebas\CP04_DETECCION.cmd` sobre la validación de LaksData (142 imágenes), única disponible | mAP50 > 88,0 %, Recall > 85,0 %, inferencia ≤ 300 ms. Se reporta Observado si el conjunto no cumple la condición del informe |
| CP-05 Tracking | Video continuo a 9 fps | `scripts\pruebas\CP05_TRACKING.cmd`: video simulado a 9 fps generado con recortes reales | Error de conteo < 1,0 % y sin identificadores duplicados |
| CP-06 Estrés | Video a 9 fps, 5 sesiones sobre HTTPS/WSS, reportes | Video simulado a 9 fps y 5 sesiones por HTTP/WS en el notebook | VRAM ≤ 80 %, CPU ≤ 75 %, pérdida de fotogramas < 0,5 %, latencia lógica < 1,0 s, reportes < 3,0 s |
| CP-07 UAT | Flujos de Operario, Supervisor y Administrador | Mismos flujos sobre `http://localhost:8000` | 100 % de flujos críticos sin errores P1/P2 y usabilidad ≥ 4,0/5,0 |
