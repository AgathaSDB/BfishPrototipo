# Alineación del modelo de datos con el Anexo 8

Fecha: 10-12-2026. Cambio hecho antes de ejecutar los casos de prueba, a pedido del equipo, para que CP-02, CP-03 y la verificación de integridad se ejecuten sobre las tablas que describe el informe (Sección 10.4, Figura 7 y Tabla A7). No es la corrección de un bug detectado en una prueba: ninguna prueba se había ejecutado aún.

## Entidades implementadas

| Entidad (informe) | Tabla | Columnas |
|---|---|---|
| Rol | `rol` | id_rol, nombre_rol (UQ), descripcion |
| Usuario | `usuario` | id_usuario, id_rol (FK), username (UQ, minúsculas y sin espacios), nombre_completo, password_hash (PBKDF2), activo, fecha_creacion |
| Configuracion_Umbral | `configuracion_umbral` | id_config, id_usuario (FK), umbral_confianza NUMERIC(4,3), umbral_merma_pct NUMERIC(4,2), vigente_desde, vigente (índice único parcial: una sola vigente) |
| Lote_Turno | `lote_turno` | id_turno, id_usuario (FK), id_config (FK), codigo_lote, nombre_turno, fecha_inicio, fecha_cierre (CHECK posterior a fecha_inicio), estado (Abierto o Cerrado), merma_balanza_kg; total_filetes es derivado (COUNT, no se almacena) |
| Registro_Filete | `registro_filete` | id_filete (UUID), id_turno (FK), id_track (UNIQUE id_turno, id_track), timestamp_captura, resultado, clase_defecto, confianza_yolo NUMERIC(4,3) |
| Alerta | `alerta` | id_alerta, id_turno (FK), id_filete (FK, nulo en Merma; CHECK según tipo), tipo_alerta (Defecto o Merma), valor_detectado, umbral_disparado, estado (Activa, Atendida o Cerrada), timestamp_alerta |
| Medida_Correctiva | `medida_correctiva` | id_medida, id_alerta (FK, UQ), id_usuario (FK), causa, accion_aplicada, resultado (Normalizada o Línea detenida), fecha_registro |
| Auditoria_Cambio | `auditoria_cambio` | id_auditoria, id_usuario (FK), entidad_afectada, id_registro, accion (Crear, Modificar o Desactivar), valor_anterior (JSON), valor_nuevo (JSON), fecha_hora; solo inserciones, con disparadores que bloquean UPDATE y DELETE |

Total: 55 columnas almacenadas más el atributo derivado total_filetes, 56 atributos como en la Tabla A7.

## Diferencias del Paso 0 que quedan resueltas

| ID | Estado |
|---|---|
| D1 Rol | Resuelta: tabla `rol` con los tres perfiles cargados por la migración 0002 |
| D2 Usuario | Resuelta: id_rol, nombre_completo y fecha_creacion con fecha y hora |
| D3 Configuracion_Umbral | Resuelta: cada ajuste crea una configuración nueva y la anterior queda como histórica; cada turno guarda la suya en id_config |
| D4 Lote_Turno | Resuelta: id_config, codigo_lote (se pide al abrir el turno), estado y merma_balanza_kg (al cerrar o después, en la trazabilidad del turno); total_filetes pasa a ser derivado |
| D5 Registro_Filete | Resuelta: id_track con UNIQUE (id_turno, id_track), confianza NUMERIC(4,3) y clases con el dominio del informe |
| D6 Alerta | Resuelta: id_filete, valor_detectado, umbral vigente en umbral_disparado y estado. Las desconexiones de cámara ya no se guardan como alerta: se cuentan en `disponibilidad_turno` |
| D7 Medida_Correctiva | Resuelta: causa, accion_aplicada y resultado; la alerta pasa a Atendida |
| D8 Auditoria_Cambio | Resuelta: se auditan umbrales, apertura y cierre de turnos, pesaje de merma, medidas correctivas y usuarios (alta, cambio y desactivación) |

## Diferencias que se mantienen

| ID | Motivo |
|---|---|
| D9 Tablas extra | Se mantienen tres tablas auxiliares que no cambian las ocho entidades: `seguimiento_defecto` (evidencia, latencia y retiro), `disponibilidad_turno` (KPI 3) y `parametro_operacion` (cámara activa y mínimo de filetes). La antigua `configuracion_sistema` desaparece |
| D15 Mínimo de 20 filetes | Se mantiene como parámetro de operación (`min_filetes_merma`), fuera de Configuracion_Umbral. Si el equipo prefiere el criterio exacto del informe, basta con fijarlo en 1 desde la página de umbrales |
| D10 a D14, D16 y D17 | Sin cambios en esta etapa |

## Cómo se asigna id_track

ByteTrack numera sus tracks desde 1 cada vez que el motor o la cámara se reinician, así que su número por sí solo no garantiza la unicidad dentro del turno. El motor asigna a cada pieza decidida (una por track) el siguiente número de un contador guardado en `vision/logs/ultimo_id_track.txt`, que sobrevive a los reinicios. El número interno de ByteTrack se sigue enviando como `track_id` solo para depuración. Si llega una pieza con un id_track ya registrado en el turno, el backend la rechaza como `id_track_duplicado` y no la cuenta dos veces.

## Efecto en la demo del notebook

La base SQLite de la demo se creó con el modelo anterior y no se puede migrar en el lugar. Al iniciar la demo, el comando `verificar_esquema` lo detecta y pide ejecutar `REINICIAR_DATOS_DEMO.cmd`, que pide confirmación (S/N) y recrea la base solo con datos de demostración.
