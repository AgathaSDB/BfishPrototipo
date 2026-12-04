"""Lógica de negocio del Sistema Bfish (capa de servicios).

Todas las reglas operativas se concentran aquí para que sean independientes
del canal de entrada (socket TCP, API REST o vistas web) y puedan probarse
de forma unitaria (pruebas de caja blanca, Tabla 16).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.db.models import Count, F, Max, Q
from django.utils import timezone

from .models import (
    Alerta,
    ClaseDefecto,
    ConfiguracionSistema,
    DecisionCorrectiva,
    FuenteCamara,
    LoteTurno,
    MedidaCorrectiva,
    NombreTurno,
    RegistroFilete,
    ResultadoFilete,
    Rol,
    TipoAlerta,
    UsuarioRoles,
)

logger = logging.getLogger("bfish")
auditoria = logging.getLogger("bfish.auditoria")
log_latencia = logging.getLogger("bfish.latencia")

GRUPO_LINEA = "linea_primaria"


class ErrorNegocio(Exception):
    """Violación de una regla operativa (p. ej., abrir dos turnos)."""


class ErrorValidacion(ValueError):
    """Payload de inferencia mal formado."""


# ---------------------------------------------------------------------------
# Notificaciones en tiempo real (interfaz I_Alertas_TiempoReal)
# ---------------------------------------------------------------------------


def notificar(evento: dict) -> None:
    """Empuja un evento a todos los Dashboards conectados por WebSocket.

    Nunca interrumpe la ingesta: si la capa de canales falla, solo se registra.
    """
    capa = get_channel_layer()
    if capa is None:
        return
    try:
        async_to_sync(capa.group_send)(GRUPO_LINEA, {"type": "evento.linea", "data": evento})
    except Exception:  # noqa: BLE001 - la notificación es best-effort
        logger.exception("No fue posible notificar el evento %s", evento.get("evento"))


def notificar_al_confirmar(evento: dict) -> None:
    """Notifica solo cuando la transacción se confirma en PostgreSQL."""
    transaction.on_commit(lambda: notificar(evento))


# ---------------------------------------------------------------------------
# Turnos (Proceso 1 y cierre del Proceso 3)
# ---------------------------------------------------------------------------


def obtener_turno_activo() -> LoteTurno | None:
    return LoteTurno.objects.activos().select_related("id_usuario").first()


def turno_para_instante(instante: datetime) -> LoteTurno | None:
    """Turno cuyo intervalo contiene el instante de captura (útil para el buffer)."""
    return (
        LoteTurno.objects.filter(fecha_inicio__lte=instante)
        .filter(Q(fecha_cierre__isnull=True) | Q(fecha_cierre__gte=instante))
        .order_by("-fecha_inicio")
        .first()
    )


@transaction.atomic
def abrir_turno(usuario: UsuarioRoles, nombre_turno: str) -> LoteTurno:
    """Registra la apertura del lote/turno y habilita la línea."""
    if not usuario.es_supervisor:
        raise PermissionError("Solo Supervisor o Administrador pueden abrir turnos.")
    # Bloqueo del registro de configuración como semáforo de apertura.
    ConfiguracionSistema.actual()
    ConfiguracionSistema.objects.select_for_update().get(pk=1)
    if LoteTurno.objects.activos().exists():
        raise ErrorNegocio("Ya existe un turno abierto. Ciérrelo antes de abrir otro.")
    nombre = (nombre_turno or "").strip()
    if nombre not in NombreTurno.values:
        raise ErrorNegocio("Seleccione el turno: Turno A o Turno B.")
    turno = LoteTurno.objects.create(id_usuario=usuario, nombre_turno=nombre)
    auditoria.info("APERTURA_TURNO turno=%s usuario=%s", turno.id_turno, usuario.id_usuario)
    notificar_al_confirmar({"evento": "turno", "estado": "abierto", **resumen_turno(turno)})
    return turno


@transaction.atomic
def cerrar_turno(turno: LoteTurno, usuario: UsuarioRoles) -> LoteTurno:
    """Cierra el turno y consolida las métricas (registro de auditoría)."""
    if not usuario.es_supervisor:
        raise PermissionError("Solo Supervisor o Administrador pueden cerrar turnos.")
    turno = LoteTurno.objects.select_for_update().get(pk=turno.pk)
    if not turno.activo:
        raise ErrorNegocio("El turno ya se encuentra cerrado.")
    turno.total_filetes = turno.filetes.count()
    turno.fecha_cierre = timezone.now()
    turno.save(update_fields=["total_filetes", "fecha_cierre"])
    stats = estadisticas_turno(turno)
    auditoria.info(
        "CIERRE_TURNO turno=%s usuario=%s total=%s merma=%.2f%%",
        turno.id_turno,
        usuario.id_usuario,
        stats["total"],
        stats["tasa_merma"],
    )
    notificar_al_confirmar({"evento": "turno", "estado": "cerrado", **resumen_turno(turno)})
    return turno


def estadisticas_turno(turno: LoteTurno) -> dict:
    """Métricas del turno calculadas en una sola consulta agregada."""
    agregados = turno.filetes.aggregate(
        total=Count("id_filete"),
        defectuosos=Count("id_filete", filter=Q(resultado=ResultadoFilete.DEFECTUOSO)),
    )
    total = agregados["total"] or 0
    defectuosos = agregados["defectuosos"] or 0
    por_clase = {clase.value: 0 for clase in ClaseDefecto}
    for fila in (
        turno.filetes.filter(resultado=ResultadoFilete.DEFECTUOSO)
        .values("clase_defecto")
        .annotate(n=Count("id_filete"))
    ):
        por_clase[fila["clase_defecto"]] = fila["n"]
    config = ConfiguracionSistema.actual()
    tasa = round(defectuosos * 100.0 / total, 2) if total else 0.0
    return {
        "total": total,
        "defectuosos": defectuosos,
        "conformes": total - defectuosos,
        "tasa_merma": tasa,
        "umbral_merma": config.umbral_merma,
        "por_clase": por_clase,
        "merma_superada": total >= config.min_filetes_merma and tasa > config.umbral_merma,
    }


def resumen_turno(turno: LoteTurno | None) -> dict:
    if turno is None:
        return {"turno": None}
    return {
        "turno": {
            "id_turno": turno.id_turno,
            "nombre_turno": turno.nombre_turno,
            "fecha_inicio": turno.fecha_inicio.isoformat(),
            "fecha_cierre": turno.fecha_cierre.isoformat() if turno.fecha_cierre else None,
            "responsable": turno.id_usuario.username,
            "activo": turno.activo,
        },
        "stats": estadisticas_turno(turno),
    }


# ---------------------------------------------------------------------------
# Ingesta de inferencias (interfaz I_Ingesta_Inferencias, Proceso 2)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Inferencia:
    id_filete: uuid.UUID
    timestamp_captura: datetime
    ts_captura_ms: float
    resultado: str
    clase_defecto: str | None
    confianza_yolo: float
    track_id: int | None


def validar_inferencia(payload: dict) -> Inferencia:
    """Valida y normaliza el payload JSON enviado por el motor de visión."""
    try:
        id_filete = uuid.UUID(str(payload["id_filete"]))
        ts_ms = float(payload["timestamp_captura"])
        resultado = str(payload["resultado"])
        confianza = float(payload["confianza_yolo"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ErrorValidacion(f"Payload de inferencia inválido: {exc}") from exc

    if resultado not in ResultadoFilete.values:
        raise ErrorValidacion(f"Resultado desconocido: {resultado}")
    if not 0.0 <= confianza <= 1.0:
        raise ErrorValidacion("confianza_yolo debe estar entre 0 y 1.")
    clase = payload.get("clase_defecto") or None
    if resultado == ResultadoFilete.DEFECTUOSO:
        if clase not in ClaseDefecto.values:
            raise ErrorValidacion(f"Clase de defecto desconocida: {clase}")
    else:
        clase = None
    track = payload.get("track_id")
    return Inferencia(
        id_filete=id_filete,
        timestamp_captura=datetime.fromtimestamp(ts_ms / 1000.0, tz=UTC),
        ts_captura_ms=ts_ms,
        resultado=resultado,
        clase_defecto=clase,
        confianza_yolo=confianza,
        track_id=int(track) if track is not None else None,
    )


@transaction.atomic
def procesar_inferencia(payload: dict) -> dict:
    """Persiste un filete inspeccionado, emite alertas y evalúa la merma.

    Es idempotente respecto de id_filete: reenviar el mismo payload (por
    ejemplo, desde el buffer en disco) no duplica registros.
    """
    inf = validar_inferencia(payload)
    turno = turno_para_instante(inf.timestamp_captura)
    if turno is None:
        return {"registrado": False, "motivo": "sin_turno_activo"}

    registro, creado = RegistroFilete.objects.get_or_create(
        id_filete=inf.id_filete,
        defaults={
            "id_turno": turno,
            "timestamp_captura": inf.timestamp_captura,
            "resultado": inf.resultado,
            "clase_defecto": inf.clase_defecto,
            "confianza_yolo": inf.confianza_yolo,
        },
    )
    if not creado:
        return {"registrado": False, "motivo": "duplicado"}

    LoteTurno.objects.filter(pk=turno.pk).update(total_filetes=F("total_filetes") + 1)

    alerta_unitaria = None
    if inf.resultado == ResultadoFilete.DEFECTUOSO:
        alerta_unitaria = Alerta.objects.create(
            id_turno=turno,
            tipo_alerta=TipoAlerta.DEFECTO_UNITARIO,
            umbral_disparado=inf.confianza_yolo,
        )

    stats = estadisticas_turno(turno)
    alerta_merma = evaluar_merma(turno, stats)

    evento = {
        "evento": "defecto" if alerta_unitaria else "filete",
        "id_filete": str(registro.id_filete),
        "track_id": inf.track_id,
        "resultado": inf.resultado,
        "clase_defecto": inf.clase_defecto,
        "confianza_yolo": round(inf.confianza_yolo, 3),
        "ts_captura_ms": inf.ts_captura_ms,
        "id_alerta": alerta_unitaria.id_alerta if alerta_unitaria else None,
        "stats": stats,
    }
    notificar_al_confirmar(evento)
    if alerta_merma:
        notificar_al_confirmar(serializar_alerta(alerta_merma) | {"evento": "merma_critica"})
    return {"registrado": True, "id_turno": turno.id_turno, "stats": stats}


def evaluar_merma(turno: LoteTurno, stats: dict | None = None) -> Alerta | None:
    """Escala una alerta de Merma Crítica cuando la tasa supera el umbral.

    Reglas para evitar alertas repetidas en cada filete:
    * Se exige un mínimo de filetes procesados (min_filetes_merma).
    * Si existe una alerta de merma sin medida correctiva, no se duplica.
    * Tras registrar la medida, se espera otro bloque de min_filetes_merma
      filetes antes de volver a escalar.
    """
    config = ConfiguracionSistema.actual()
    stats = stats or estadisticas_turno(turno)
    if not stats["merma_superada"]:
        return None
    ultima = turno.alertas.filter(tipo_alerta=TipoAlerta.MERMA_CRITICA).order_by("-timestamp_alerta").first()
    if ultima is not None:
        medida = MedidaCorrectiva.objects.filter(alerta=ultima).first()
        if medida is None:
            return None
        nuevos = turno.filetes.filter(timestamp_captura__gt=medida.timestamp).count()
        if nuevos < config.min_filetes_merma:
            return None
    alerta = Alerta.objects.create(
        id_turno=turno,
        tipo_alerta=TipoAlerta.MERMA_CRITICA,
        umbral_disparado=stats["tasa_merma"],
    )
    auditoria.warning(
        "MERMA_CRITICA turno=%s tasa=%.2f%% umbral=%.2f%%",
        turno.id_turno,
        stats["tasa_merma"],
        config.umbral_merma,
    )
    return alerta


def serializar_alerta(alerta: Alerta) -> dict:
    medida = getattr(alerta, "medida_correctiva", None)
    return {
        "id_alerta": alerta.id_alerta,
        "id_turno": alerta.id_turno_id,
        "tipo_alerta": alerta.tipo_alerta,
        "umbral_disparado": round(alerta.umbral_disparado, 3),
        "timestamp_alerta": alerta.timestamp_alerta.isoformat(),
        "usuario": alerta.id_usuario.username if alerta.id_usuario else None,
        "gestionada": medida is not None,
    }


def alertas_recientes(turno: LoteTurno | None, desde_id: int = 0, limite: int = 50) -> list:
    if turno is None:
        return []
    qs = (
        turno.alertas.select_related("id_usuario", "medida_correctiva")
        .filter(id_alerta__gt=desde_id)
        .order_by("-id_alerta")[:limite]
    )
    return [serializar_alerta(a) for a in qs]


# ---------------------------------------------------------------------------
# Umbrales, medidas correctivas, cámara y latencia
# ---------------------------------------------------------------------------


@transaction.atomic
def ajustar_umbrales(
    usuario: UsuarioRoles,
    umbral_confianza: float,
    umbral_merma: float,
    min_filetes_merma: int,
) -> ConfiguracionSistema:
    """Modifica los umbrales con trazabilidad de usuario y marca temporal."""
    if not usuario.es_supervisor:
        raise PermissionError("Solo Supervisor o Administrador pueden ajustar umbrales.")
    config = ConfiguracionSistema.objects.select_for_update().get(pk=ConfiguracionSistema.actual().pk)
    cambios = {
        "umbral_confianza": (config.umbral_confianza, float(umbral_confianza)),
        "umbral_merma": (config.umbral_merma, float(umbral_merma)),
        "min_filetes_merma": (config.min_filetes_merma, int(min_filetes_merma)),
    }
    for campo, (_, nuevo) in cambios.items():
        setattr(config, campo, nuevo)
    config.actualizado_por = usuario
    config.full_clean()
    config.save()

    turno = obtener_turno_activo()
    for campo, (anterior, nuevo) in cambios.items():
        if anterior == nuevo:
            continue
        auditoria.info(
            "AJUSTE_UMBRAL campo=%s anterior=%s nuevo=%s usuario=%s",
            campo,
            anterior,
            nuevo,
            usuario.id_usuario,
        )
        if turno is not None and campo != "min_filetes_merma":
            Alerta.objects.create(
                id_turno=turno,
                id_usuario=usuario,
                tipo_alerta=TipoAlerta.AJUSTE_UMBRAL,
                umbral_disparado=nuevo,
            )
    notificar_al_confirmar({"evento": "configuracion", **configuracion_publica(config)})
    return config


def configuracion_publica(config: ConfiguracionSistema | None = None) -> dict:
    """Configuración vigente. El motor de visión la recibe en cada acuse."""
    config = config or ConfiguracionSistema.actual()
    return {
        "umbral_confianza": config.umbral_confianza,
        "umbral_merma": config.umbral_merma,
        "min_filetes_merma": config.min_filetes_merma,
        "fuente_camara": config.fuente_camara,
        "iphone_url": config.iphone_direccion,
    }


PUERTO_DROIDCAM = 4747


def normalizar_direccion_iphone(direccion: str) -> str:
    """Convierte '192.168.0.10' en 'http://192.168.0.10:4747/video' (DroidCam)."""
    direccion = (direccion or "").strip()
    if not direccion:
        return ""
    if "://" in direccion:
        return direccion
    if ":" not in direccion:
        direccion = f"{direccion}:{PUERTO_DROIDCAM}"
    return f"http://{direccion}/video"


@transaction.atomic
def cambiar_camara(usuario: UsuarioRoles, fuente: str, direccion_iphone: str = "") -> ConfiguracionSistema:
    """Selecciona la cámara del motor de visión (webcam del computador o iPhone).

    Disponible para todos los perfiles (también Operario): si la cámara del
    iPhone falla en plena línea, el operario puede pasar a la webcam.
    """
    if not usuario.tiene_rol_minimo(Rol.OPERARIO):
        raise PermissionError("La cuenta debe estar habilitada para cambiar la cámara.")
    if fuente not in FuenteCamara.values:
        raise ErrorNegocio("Cámara no válida.")
    config = ConfiguracionSistema.objects.select_for_update().get(pk=ConfiguracionSistema.actual().pk)
    url = normalizar_direccion_iphone(direccion_iphone)
    if fuente == FuenteCamara.IPHONE:
        url = url or config.iphone_direccion
        if not url:
            raise ErrorNegocio("Escriba la IP que muestra DroidCam en el iPhone.")
    anterior = config.fuente_camara
    config.fuente_camara = fuente
    if url:
        config.iphone_direccion = url[:200]
    config.actualizado_por = usuario
    config.save()
    auditoria.info(
        "CAMBIO_CAMARA anterior=%s nueva=%s direccion=%s usuario=%s",
        anterior,
        fuente,
        config.iphone_direccion,
        usuario.id_usuario,
    )
    notificar_al_confirmar({"evento": "configuracion", **configuracion_publica(config)})
    return config


@transaction.atomic
def registrar_medida_correctiva(
    usuario: UsuarioRoles, alerta: Alerta, decision: str, descripcion: str
) -> MedidaCorrectiva:
    """Registra la acción del Supervisor ante una Merma Crítica (Proceso 3)."""
    if not usuario.es_supervisor:
        raise PermissionError("Solo Supervisor o Administrador registran medidas.")
    if alerta.tipo_alerta != TipoAlerta.MERMA_CRITICA:
        raise ErrorNegocio("Solo las alertas de Merma Crítica requieren medida correctiva.")
    if MedidaCorrectiva.objects.filter(alerta=alerta).exists():
        raise ErrorNegocio("La alerta ya cuenta con una medida correctiva.")
    if decision not in DecisionCorrectiva.values:
        raise ErrorNegocio("Decisión no válida.")
    if not (descripcion or "").strip():
        raise ErrorNegocio("Describa la medida aplicada.")
    medida = MedidaCorrectiva.objects.create(
        alerta=alerta, usuario=usuario, decision=decision, descripcion=descripcion.strip()
    )
    Alerta.objects.filter(pk=alerta.pk, id_usuario__isnull=True).update(id_usuario=usuario)
    auditoria.info(
        "MEDIDA_CORRECTIVA alerta=%s decision=%s usuario=%s",
        alerta.id_alerta,
        decision,
        usuario.id_usuario,
    )
    notificar_al_confirmar(
        {"evento": "medida_correctiva", "id_alerta": alerta.id_alerta, "decision": decision}
    )
    return medida


_estado_camara: dict = {"camara": None}


def registrar_estado_motor(payload: dict) -> dict:
    """Recibe el latido del motor de visión y avisa desconexiones de cámara."""
    estado = {
        "evento": "estado_motor",
        "camara": payload.get("camara", "desconocido"),
        "fps": payload.get("fps"),
        "fuente": payload.get("fuente"),
        "detector": payload.get("detector"),
        "inferencia_ms": payload.get("inferencia_ms"),
    }
    anterior = _estado_camara.get("camara")
    _estado_camara["camara"] = estado["camara"]
    if anterior == "conectada" and estado["camara"] == "desconectada":
        turno = obtener_turno_activo()
        if turno is not None:
            Alerta.objects.create(id_turno=turno, tipo_alerta=TipoAlerta.FALLA_CAMARA, umbral_disparado=0.0)
        auditoria.error("CAMARA_DESCONECTADA fuente=%s", estado["fuente"])
    notificar(estado)
    return estado


def registrar_latencia(id_filete: str, ts_captura_ms: float, ts_render_ms: float) -> float:
    """KPI 2: T_total = t_alerta_dashboard - t_captura_cámara (en ms)."""
    latencia = float(ts_render_ms) - float(ts_captura_ms)
    log_latencia.info(
        "%s,%s,%.0f,%.0f,%.1f",
        timezone.now().isoformat(),
        id_filete,
        ts_captura_ms,
        ts_render_ms,
        latencia,
    )
    return latencia


def ultima_actividad(turno: LoteTurno) -> datetime | None:
    return turno.filetes.aggregate(m=Max("timestamp_captura"))["m"]
