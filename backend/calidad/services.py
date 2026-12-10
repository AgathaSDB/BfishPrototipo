"""Lógica de negocio del Sistema Bfish (capa de servicios).

Todas las reglas operativas se concentran aquí para que sean independientes
del canal de entrada (socket TCP, API REST o vistas web) y puedan probarse
de forma unitaria (pruebas de caja blanca, Tabla 16).
"""

from __future__ import annotations

import base64
import binascii
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, models, transaction
from django.db.models import Avg, Count, Q
from django.urls import reverse
from django.utils import timezone

from .models import (
    AccionAuditoria,
    Alerta,
    AuditoriaCambio,
    ClaseDefecto,
    ConfiguracionUmbral,
    DisponibilidadTurno,
    EntidadAuditada,
    EstadoAlerta,
    EstadoTurno,
    FuenteCamara,
    LoteTurno,
    MedidaCorrectiva,
    NombreRol,
    NombreTurno,
    ParametroOperacion,
    RegistroFilete,
    ResultadoFilete,
    ResultadoMedida,
    SeguimientoDefecto,
    TipoAlerta,
    Usuario,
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
# Auditoria_Cambio (control A.8.15) y umbrales vigentes
# ---------------------------------------------------------------------------


def _json(valor):
    """Valores serializables para las columnas JSONB de Auditoria_Cambio."""
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, datetime):
        return valor.isoformat()
    return valor


def registrar_auditoria(
    usuario: Usuario,
    entidad: str,
    id_registro,
    accion: str,
    nuevo: dict,
    anterior: dict | None = None,
) -> AuditoriaCambio:
    """Inserta una fila en Auditoria_Cambio y la replica en logs/auditoria.log."""
    fila = AuditoriaCambio.objects.create(
        id_usuario=usuario,
        entidad_afectada=entidad,
        id_registro=str(id_registro),
        accion=accion,
        valor_anterior={k: _json(v) for k, v in anterior.items()} if anterior is not None else None,
        valor_nuevo={k: _json(v) for k, v in nuevo.items()},
    )
    auditoria.info(
        "AUDITORIA id=%s entidad=%s registro=%s accion=%s usuario=%s anterior=%s nuevo=%s",
        fila.id_auditoria,
        entidad,
        fila.id_registro,
        accion,
        usuario.id_usuario,
        fila.valor_anterior,
        fila.valor_nuevo,
    )
    return fila


def config_vigente() -> ConfiguracionUmbral:
    """Umbrales vigentes (o los valores de diseño si aún no se define ninguno)."""
    return ConfiguracionUmbral.objects.vigente_actual()


def _valores_config(config: ConfiguracionUmbral) -> dict:
    return {
        "umbral_confianza": config.umbral_confianza,
        "umbral_merma_pct": config.umbral_merma_pct,
    }


@transaction.atomic
def nueva_config(usuario: Usuario, umbral_confianza, umbral_merma_pct) -> ConfiguracionUmbral:
    """Crea la nueva configuración vigente y deja la anterior como histórica."""
    config = ConfiguracionUmbral(
        id_usuario=usuario,
        umbral_confianza=Decimal(str(umbral_confianza)).quantize(Decimal("0.001")),
        umbral_merma_pct=Decimal(str(umbral_merma_pct)).quantize(Decimal("0.01")),
        vigente=True,
    )
    # Valida rangos antes de tocar la configuración vigente.
    config.full_clean(validate_constraints=False)
    anterior = ConfiguracionUmbral.objects.select_for_update().filter(vigente=True).first()
    if anterior is not None:
        anterior.vigente = False
        anterior.save(update_fields=["vigente"])
    config.save()
    registrar_auditoria(
        usuario,
        EntidadAuditada.CONFIGURACION_UMBRAL,
        config.id_config,
        AccionAuditoria.MODIFICAR if anterior else AccionAuditoria.CREAR,
        {"id_config": config.id_config, **_valores_config(config)},
        {"id_config": anterior.id_config, **_valores_config(anterior)} if anterior else None,
    )
    return config


# ---------------------------------------------------------------------------
# Turnos (Proceso 1 y cierre del Proceso 3)
# ---------------------------------------------------------------------------


def obtener_turno_activo() -> LoteTurno | None:
    return LoteTurno.objects.activos().select_related("id_usuario", "id_config").first()


def turno_para_instante(instante: datetime) -> LoteTurno | None:
    """Turno cuyo intervalo contiene el instante de captura (útil para el buffer)."""
    return (
        LoteTurno.objects.filter(fecha_inicio__lte=instante)
        .filter(Q(fecha_cierre__isnull=True) | Q(fecha_cierre__gte=instante))
        .order_by("-fecha_inicio")
        .first()
    )


def _valores_turno(turno: LoteTurno) -> dict:
    return {
        "codigo_lote": turno.codigo_lote,
        "nombre_turno": turno.nombre_turno,
        "id_config": turno.id_config_id,
        "estado": turno.estado,
        "fecha_inicio": turno.fecha_inicio,
        "fecha_cierre": turno.fecha_cierre,
        "merma_balanza_kg": turno.merma_balanza_kg,
    }


@transaction.atomic
def abrir_turno(usuario: Usuario, nombre_turno: str, codigo_lote: str) -> LoteTurno:
    """Registra la apertura del lote/turno con los umbrales vigentes (CU-04)."""
    if not usuario.es_supervisor:
        raise PermissionError("Solo Supervisor o Administrador pueden abrir turnos.")
    if LoteTurno.objects.activos().exists():
        raise ErrorNegocio("Ya existe un turno abierto. Ciérrelo antes de abrir otro.")
    nombre = (nombre_turno or "").strip()
    if nombre not in NombreTurno.values:
        raise ErrorNegocio("Seleccione el turno: Turno A o Turno B.")
    codigo = (codigo_lote or "").strip()
    if not codigo:
        raise ErrorNegocio("Escriba el código del lote de producción.")
    config = config_vigente()
    if config.pk is None:
        # Primera apertura: se registran los umbrales de diseño como vigentes.
        config = nueva_config(usuario, config.umbral_confianza, config.umbral_merma_pct)
    turno = LoteTurno(id_usuario=usuario, id_config=config, codigo_lote=codigo, nombre_turno=nombre)
    try:
        turno.full_clean(exclude=["id_usuario", "id_config"], validate_constraints=False)
    except ValidationError as exc:
        raise ErrorNegocio(
            "Código de lote no válido: hasta 20 letras, números, punto, guion o barra, sin espacios."
        ) from exc
    try:
        with transaction.atomic():
            turno.save()
    except IntegrityError as exc:
        # El índice único parcial impide dos turnos abiertos aunque lleguen a la vez.
        raise ErrorNegocio("Ya existe un turno abierto. Ciérrelo antes de abrir otro.") from exc
    registrar_auditoria(
        usuario, EntidadAuditada.LOTE_TURNO, turno.id_turno, AccionAuditoria.CREAR, _valores_turno(turno)
    )
    notificar_al_confirmar({"evento": "turno", "estado": "abierto", **resumen_turno(turno)})
    return turno


def _merma_kg(valor) -> Decimal | None:
    if valor in (None, ""):
        return None
    try:
        kg = Decimal(str(valor).replace(",", ".")).quantize(Decimal("0.01"))
    except ArithmeticError as exc:
        raise ErrorNegocio("La merma de balanza debe ser un número en kilogramos.") from exc
    if kg < 0 or kg >= Decimal("1000000"):
        raise ErrorNegocio("La merma de balanza debe estar entre 0 y 999.999,99 kg.")
    return kg


@transaction.atomic
def cerrar_turno(turno: LoteTurno, usuario: Usuario, merma_balanza_kg=None) -> LoteTurno:
    """Cierra el turno, cierra sus alertas y consolida las métricas (auditoría)."""
    if not usuario.es_supervisor:
        raise PermissionError("Solo Supervisor o Administrador pueden cerrar turnos.")
    turno = LoteTurno.objects.select_for_update().get(pk=turno.pk)
    if not turno.activo:
        raise ErrorNegocio("El turno ya se encuentra cerrado.")
    anterior = _valores_turno(turno)
    turno.fecha_cierre = timezone.now()
    turno.estado = EstadoTurno.CERRADO
    turno.merma_balanza_kg = _merma_kg(merma_balanza_kg)
    turno.save(update_fields=["fecha_cierre", "estado", "merma_balanza_kg"])
    turno.alertas.exclude(estado=EstadoAlerta.CERRADA).update(estado=EstadoAlerta.CERRADA)
    registrar_auditoria(
        usuario,
        EntidadAuditada.LOTE_TURNO,
        turno.id_turno,
        AccionAuditoria.MODIFICAR,
        _valores_turno(turno),
        anterior,
    )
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


@transaction.atomic
def registrar_merma_balanza(turno: LoteTurno, usuario: Usuario, merma_balanza_kg) -> LoteTurno:
    """Registra o corrige el pesaje de merma en balanza de un turno (KPI 4)."""
    if not usuario.es_supervisor:
        raise PermissionError("Solo Supervisor o Administrador registran el pesaje.")
    turno = LoteTurno.objects.select_for_update().get(pk=turno.pk)
    kg = _merma_kg(merma_balanza_kg)
    if kg is None:
        raise ErrorNegocio("Escriba la merma pesada en kilogramos.")
    if kg == turno.merma_balanza_kg:
        return turno
    anterior = _valores_turno(turno)
    turno.merma_balanza_kg = kg
    turno.save(update_fields=["merma_balanza_kg"])
    registrar_auditoria(
        usuario,
        EntidadAuditada.LOTE_TURNO,
        turno.id_turno,
        AccionAuditoria.MODIFICAR,
        _valores_turno(turno),
        anterior,
    )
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
    # Turno abierto: rige la configuración vigente (puede ajustarse durante el
    # turno). Turno cerrado: la configuración con que se abrió.
    config = config_vigente() if turno.activo else turno.id_config
    umbral = float(config.umbral_merma_pct)
    minimo = ParametroOperacion.actual().min_filetes_merma
    tasa = round(defectuosos * 100.0 / total, 2) if total else 0.0
    return {
        "total": total,
        "defectuosos": defectuosos,
        "conformes": total - defectuosos,
        "tasa_merma": tasa,
        "umbral_merma": umbral,
        "por_clase": por_clase,
        "merma_superada": total >= minimo and tasa > umbral,
    }


def resumen_turno(turno: LoteTurno | None) -> dict:
    if turno is None:
        return {"turno": None, "panel": panel_turno(None)}
    return {
        "turno": {
            "id_turno": turno.id_turno,
            "codigo_lote": turno.codigo_lote,
            "nombre_turno": turno.nombre_turno,
            "estado": turno.estado,
            "fecha_inicio": turno.fecha_inicio.isoformat(),
            "fecha_cierre": turno.fecha_cierre.isoformat() if turno.fecha_cierre else None,
            "responsable": turno.id_usuario.username,
            "activo": turno.activo,
        },
        "stats": (stats := estadisticas_turno(turno)),
        "panel": panel_turno(turno, stats),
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
    id_track: int
    evidencia: bytes | None = None


def decodificar_evidencia(valor) -> bytes | None:
    """Imagen JPEG en base64 enviada por el motor. Si no es válida se ignora.

    Una evidencia defectuosa no debe impedir registrar la inspección: el
    resultado del filete es el dato crítico; la imagen es complementaria.
    """
    if not valor:
        return None
    try:
        datos = base64.b64decode(str(valor), validate=True)
    except (binascii.Error, ValueError):
        logger.warning("Evidencia descartada: base64 inválido")
        return None
    if len(datos) > settings.BFISH["EVIDENCIA_MAX_BYTES"]:
        logger.warning("Evidencia descartada: %s bytes supera el máximo", len(datos))
        return None
    if not datos.startswith(b"\xff\xd8"):
        logger.warning("Evidencia descartada: no es una imagen JPEG")
        return None
    return datos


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
    # id_track: identificador ByteTrack único dentro del turno (RF5). Los motores
    # anteriores solo enviaban track_id; se acepta como respaldo.
    track = payload.get("id_track", payload.get("track_id"))
    try:
        id_track = int(track)
    except (TypeError, ValueError) as exc:
        raise ErrorValidacion("Falta id_track (identificador de seguimiento ByteTrack).") from exc
    if not 0 <= id_track <= 2_147_483_647:
        raise ErrorValidacion("id_track fuera de rango.")
    return Inferencia(
        id_filete=id_filete,
        timestamp_captura=datetime.fromtimestamp(ts_ms / 1000.0, tz=UTC),
        ts_captura_ms=ts_ms,
        resultado=resultado,
        clase_defecto=clase,
        confianza_yolo=confianza,
        id_track=id_track,
        evidencia=decodificar_evidencia(payload.get("evidencia_jpg"))
        if resultado == ResultadoFilete.DEFECTUOSO
        else None,
    )


@transaction.atomic
def procesar_inferencia(payload: dict) -> dict:
    """Persiste un filete inspeccionado, emite alertas y evalúa la merma.

    Es idempotente: reenviar el mismo payload (por ejemplo, desde el buffer en
    disco) no duplica registros, y una pieza ya contada en el turno con el
    mismo id_track se rechaza (UNIQUE id_turno, id_track).
    """
    inf = validar_inferencia(payload)
    turno = turno_para_instante(inf.timestamp_captura)
    if turno is None:
        return {"registrado": False, "motivo": "sin_turno_activo"}
    if RegistroFilete.objects.filter(pk=inf.id_filete).exists():
        return {"registrado": False, "motivo": "duplicado"}
    if RegistroFilete.objects.filter(id_turno=turno, id_track=inf.id_track).exists():
        logger.warning("Pieza ya contada: turno=%s id_track=%s", turno.id_turno, inf.id_track)
        return {"registrado": False, "motivo": "id_track_duplicado"}

    try:
        with transaction.atomic():
            registro = RegistroFilete.objects.create(
                id_filete=inf.id_filete,
                id_turno=turno,
                id_track=inf.id_track,
                timestamp_captura=inf.timestamp_captura,
                resultado=inf.resultado,
                clase_defecto=inf.clase_defecto,
                confianza_yolo=Decimal(str(inf.confianza_yolo)).quantize(Decimal("0.001")),
            )
    except IntegrityError:
        # Otro proceso registró la misma pieza en paralelo.
        return {"registrado": False, "motivo": "duplicado"}

    alerta_unitaria = None
    seguimiento = None
    if inf.resultado == ResultadoFilete.DEFECTUOSO:
        alerta_unitaria = Alerta.objects.create(
            id_turno=turno,
            id_filete=registro,
            tipo_alerta=TipoAlerta.DEFECTO,
            valor_detectado=_pct(registro.confianza_yolo * 100),
            umbral_disparado=_pct(config_vigente().umbral_confianza * 100),
        )
        seguimiento = SeguimientoDefecto(filete=registro)
        if inf.evidencia:
            seguimiento.evidencia.save(f"{registro.id_filete}.jpg", ContentFile(inf.evidencia), save=False)
        seguimiento.save()

    stats = estadisticas_turno(turno)
    alerta_merma = evaluar_merma(turno, stats)

    evento = {
        "evento": "defecto" if alerta_unitaria else "filete",
        "id_filete": str(registro.id_filete),
        "id_track": inf.id_track,
        "resultado": inf.resultado,
        "clase_defecto": inf.clase_defecto,
        "confianza_yolo": float(registro.confianza_yolo),
        "ts_captura_ms": inf.ts_captura_ms,
        "id_alerta": alerta_unitaria.id_alerta if alerta_unitaria else None,
        "timestamp_captura": inf.timestamp_captura.isoformat(),
        "evidencia_url": url_evidencia(seguimiento),
        "stats": stats,
        "panel": panel_turno(turno, stats),
    }
    notificar_al_confirmar(evento)
    if alerta_merma:
        notificar_al_confirmar(serializar_alerta(alerta_merma) | {"evento": "merma_critica"})
    return {"registrado": True, "id_turno": turno.id_turno, "stats": stats}


def _pct(valor) -> Decimal:
    """Porcentaje con dos decimales (columnas NUMERIC(5,2) de Alerta)."""
    return Decimal(str(valor)).quantize(Decimal("0.01"))


def evaluar_merma(turno: LoteTurno, stats: dict | None = None) -> Alerta | None:
    """Escala una alerta de Merma Crítica cuando la tasa supera el umbral.

    Reglas para evitar alertas repetidas en cada filete:
    * Se exige un mínimo de filetes procesados (min_filetes_merma).
    * Si existe una alerta de merma sin medida correctiva, no se duplica.
    * Tras registrar la medida, se espera otro bloque de min_filetes_merma
      filetes antes de volver a escalar.
    """
    minimo = ParametroOperacion.actual().min_filetes_merma
    stats = stats or estadisticas_turno(turno)
    if not stats["merma_superada"]:
        return None
    ultima = turno.alertas.filter(tipo_alerta=TipoAlerta.MERMA).order_by("-timestamp_alerta").first()
    if ultima is not None:
        medida = MedidaCorrectiva.objects.filter(id_alerta=ultima).first()
        if medida is None:
            return None
        nuevos = turno.filetes.filter(timestamp_captura__gt=medida.fecha_registro).count()
        if nuevos < minimo:
            return None
    alerta = Alerta.objects.create(
        id_turno=turno,
        tipo_alerta=TipoAlerta.MERMA,
        valor_detectado=_pct(stats["tasa_merma"]),
        umbral_disparado=_pct(stats["umbral_merma"]),
    )
    auditoria.warning(
        "MERMA_CRITICA alerta=%s turno=%s tasa=%.2f%% umbral=%.2f%%",
        alerta.id_alerta,
        turno.id_turno,
        stats["tasa_merma"],
        stats["umbral_merma"],
    )
    return alerta


def seguimiento_de(filete: RegistroFilete) -> SeguimientoDefecto | None:
    try:
        return filete.seguimiento
    except SeguimientoDefecto.DoesNotExist:
        return None


def url_evidencia(seguimiento: SeguimientoDefecto | None) -> str | None:
    if seguimiento is None or not seguimiento.evidencia:
        return None
    return reverse("evidencia", args=[seguimiento.filete_id])


def serializar_filete(filete: RegistroFilete) -> dict:
    """Datos de un filete defectuoso para la galería de evidencias y la alerta."""
    seguimiento = seguimiento_de(filete)
    return {
        "id_filete": str(filete.id_filete),
        "resultado": filete.resultado,
        "clase_defecto": filete.clase_defecto,
        "id_track": filete.id_track,
        "confianza_yolo": float(filete.confianza_yolo),
        "timestamp_captura": filete.timestamp_captura.isoformat(),
        "evidencia_url": url_evidencia(seguimiento),
        "retirado": bool(seguimiento and seguimiento.retirado_en),
        "tiempo_reaccion_ms": seguimiento.tiempo_reaccion_ms if seguimiento else None,
    }


def medida_de(alerta: Alerta) -> MedidaCorrectiva | None:
    try:
        return alerta.medida_correctiva
    except MedidaCorrectiva.DoesNotExist:
        return None


def serializar_alerta(alerta: Alerta) -> dict:
    medida = medida_de(alerta)
    datos = {
        "id_alerta": alerta.id_alerta,
        "id_turno": alerta.id_turno_id,
        "id_filete": str(alerta.id_filete_id) if alerta.id_filete_id else None,
        "tipo_alerta": alerta.tipo_alerta,
        "valor_detectado": float(alerta.valor_detectado),
        "umbral_disparado": float(alerta.umbral_disparado),
        "estado": alerta.estado,
        "timestamp_alerta": alerta.timestamp_alerta.isoformat(),
        "usuario": medida.id_usuario.username if medida else None,
        "gestionada": medida is not None,
    }
    if alerta.tipo_alerta == TipoAlerta.DEFECTO and alerta.id_filete_id:
        datos["filete"] = serializar_filete(alerta.id_filete)
    return datos


def alertas_recientes(turno: LoteTurno | None, desde_id: int = 0, limite: int = 50) -> list:
    if turno is None:
        return []
    qs = (
        turno.alertas.select_related("medida_correctiva__id_usuario", "id_filete__seguimiento")
        .filter(id_alerta__gt=desde_id)
        .order_by("-id_alerta")[:limite]
    )
    return [serializar_alerta(a) for a in qs]


def defectuosos_turno(turno: LoteTurno | None, limite: int | None = 12):
    """Filetes defectuosos más recientes del turno (galería de evidencias)."""
    if turno is None:
        return []
    qs = (
        turno.filetes.filter(resultado=ResultadoFilete.DEFECTUOSO)
        .select_related("seguimiento", "seguimiento__retirado_por")
        .order_by("-timestamp_captura")
    )
    return list(qs[:limite] if limite else qs)


def indicadores_turno(turno: LoteTurno) -> dict:
    """Indicadores de la prueba de aceptación (Tabla 16) y del KPI 2.

    * Retiro efectivo: defectuosos con retiro confirmado / defectuosos (meta ≥ 90 %).
    * Tiempo de reacción: alerta visual a confirmación del retiro (meta ≤ 2,0 s).
    * Latencia: captura en cámara a alerta en pantalla (meta < 1,0 s).
    """
    total = turno.filetes.filter(resultado=ResultadoFilete.DEFECTUOSO).count()
    seguimientos = SeguimientoDefecto.objects.filter(filete__id_turno=turno)
    agregados = seguimientos.aggregate(
        retirados=Count("filete", filter=Q(retirado_en__isnull=False)),
        con_evidencia=Count("filete", filter=~Q(evidencia="")),
        reaccion=Avg("tiempo_reaccion_ms"),
    )
    latencias = list(
        seguimientos.filter(latencia_ms__isnull=False)
        .order_by("latencia_ms")
        .values_list("latencia_ms", flat=True)
    )
    p95 = latencias[min(len(latencias) - 1, int(round(0.95 * (len(latencias) - 1))))] if latencias else None
    return {
        "defectuosos": total,
        "retirados": agregados["retirados"] or 0,
        "con_evidencia": agregados["con_evidencia"] or 0,
        "tasa_retiro": round((agregados["retirados"] or 0) * 100.0 / total, 1) if total else None,
        "reaccion_promedio_s": round(agregados["reaccion"] / 1000, 2) if agregados["reaccion"] else None,
        "latencia_promedio_ms": round(sum(latencias) / len(latencias)) if latencias else None,
        "latencia_p95_ms": round(p95) if p95 is not None else None,
        "mediciones_latencia": len(latencias),
        "fallas_camara": desconexiones_camara(turno),
        "disponibilidad_pct": disponibilidad_pct(turno),
    }


# ---------------------------------------------------------------------------
# Umbrales, medidas correctivas, cámara y latencia
# ---------------------------------------------------------------------------


@transaction.atomic
def ajustar_umbrales(
    usuario: Usuario,
    umbral_confianza,
    umbral_merma_pct,
    min_filetes_merma: int,
) -> ConfiguracionUmbral:
    """Modifica los umbrales con trazabilidad en Auditoria_Cambio (CU-15).

    Un cambio de umbral crea una nueva Configuracion_Umbral vigente; la
    anterior queda como histórica y los turnos ya abiertos la conservan.
    """
    if not usuario.es_supervisor:
        raise PermissionError("Solo Supervisor o Administrador pueden ajustar umbrales.")
    actual = config_vigente()
    nueva_confianza = Decimal(str(umbral_confianza)).quantize(Decimal("0.001"))
    nueva_merma = Decimal(str(umbral_merma_pct)).quantize(Decimal("0.01"))
    config = actual
    if (
        actual.pk is None
        or nueva_confianza != actual.umbral_confianza
        or nueva_merma != actual.umbral_merma_pct
    ):
        config = nueva_config(usuario, nueva_confianza, nueva_merma)

    parametros = ParametroOperacion.actual()
    if parametros.min_filetes_merma != int(min_filetes_merma):
        auditoria.info(
            "AJUSTE_PARAMETRO campo=min_filetes_merma anterior=%s nuevo=%s usuario=%s",
            parametros.min_filetes_merma,
            int(min_filetes_merma),
            usuario.id_usuario,
        )
        parametros.min_filetes_merma = int(min_filetes_merma)
        parametros.actualizado_por = usuario
        parametros.save()
    notificar_al_confirmar({"evento": "configuracion", **configuracion_publica(config, parametros)})
    return config


def configuracion_publica(
    config: ConfiguracionUmbral | None = None, parametros: ParametroOperacion | None = None
) -> dict:
    """Configuración vigente. El motor de visión la recibe en cada acuse."""
    config = config or config_vigente()
    parametros = parametros or ParametroOperacion.actual()
    return {
        "id_config": config.id_config,
        "umbral_confianza": float(config.umbral_confianza),
        "umbral_merma": float(config.umbral_merma_pct),
        "min_filetes_merma": parametros.min_filetes_merma,
        "fuente_camara": parametros.fuente_camara,
        "telefono_url": parametros.telefono_direccion,
    }


PUERTO_DROIDCAM = 4747


def normalizar_direccion_telefono(direccion: str) -> str:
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
def cambiar_camara(usuario: Usuario, fuente: str, direccion_telefono: str = "") -> ParametroOperacion:
    """Selecciona la cámara del motor de visión (webcam del computador o teléfono).

    Disponible para todos los perfiles (también Operario): si la cámara del
    teléfono falla en plena línea, el operario puede pasar a la webcam.
    """
    if not usuario.tiene_rol_minimo(NombreRol.OPERARIO):
        raise PermissionError("La cuenta debe estar habilitada para cambiar la cámara.")
    if fuente not in FuenteCamara.values:
        raise ErrorNegocio("Cámara no válida.")
    config = ParametroOperacion.objects.select_for_update().get(pk=ParametroOperacion.actual().pk)
    url = normalizar_direccion_telefono(direccion_telefono)
    if fuente == FuenteCamara.TELEFONO:
        url = url or config.telefono_direccion
        if not url:
            raise ErrorNegocio("Escriba la IP que muestra DroidCam en el teléfono.")
    anterior = config.fuente_camara
    config.fuente_camara = fuente
    if url:
        config.telefono_direccion = url[:200]
    config.actualizado_por = usuario
    config.save()
    auditoria.info(
        "CAMBIO_CAMARA anterior=%s nueva=%s direccion=%s usuario=%s",
        anterior,
        fuente,
        config.telefono_direccion,
        usuario.id_usuario,
    )
    notificar_al_confirmar({"evento": "configuracion", **configuracion_publica(parametros=config)})
    return config


@transaction.atomic
def registrar_medida_correctiva(
    usuario: Usuario, alerta: Alerta, causa: str, accion_aplicada: str, resultado: str
) -> MedidaCorrectiva:
    """Registra la medida del Supervisor ante una alerta de merma (CU-08, Proceso 3)."""
    if not usuario.es_supervisor:
        raise PermissionError("Solo Supervisor o Administrador registran medidas.")
    alerta = Alerta.objects.select_for_update().get(pk=alerta.pk)
    if alerta.tipo_alerta != TipoAlerta.MERMA:
        raise ErrorNegocio("Solo las alertas de merma requieren medida correctiva.")
    if MedidaCorrectiva.objects.filter(id_alerta=alerta).exists():
        raise ErrorNegocio("La alerta ya cuenta con una medida correctiva.")
    if resultado not in ResultadoMedida.values:
        raise ErrorNegocio("Resultado no válido.")
    causa, accion_aplicada = (causa or "").strip(), (accion_aplicada or "").strip()
    if not causa or not accion_aplicada:
        raise ErrorNegocio("Indique la causa probable y la acción aplicada.")
    medida = MedidaCorrectiva.objects.create(
        id_alerta=alerta,
        id_usuario=usuario,
        causa=causa[:200],
        accion_aplicada=accion_aplicada[:250],
        resultado=resultado,
    )
    if alerta.estado == EstadoAlerta.ACTIVA:
        alerta.estado = EstadoAlerta.ATENDIDA
        alerta.save(update_fields=["estado"])
    registrar_auditoria(
        usuario,
        EntidadAuditada.MEDIDA_CORRECTIVA,
        medida.id_medida,
        AccionAuditoria.CREAR,
        {
            "id_alerta": alerta.id_alerta,
            "causa": medida.causa,
            "accion_aplicada": medida.accion_aplicada,
            "resultado": medida.resultado,
        },
    )
    notificar_al_confirmar(
        {"evento": "medida_correctiva", "id_alerta": alerta.id_alerta, "resultado": resultado}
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
    turno = obtener_turno_activo()
    if turno is not None:
        acumular_disponibilidad(turno, estado["camara"])
    if anterior == "conectada" and estado["camara"] == "desconectada":
        if turno is not None:
            DisponibilidadTurno.objects.filter(turno=turno).update(
                desconexiones_camara=models.F("desconexiones_camara") + 1
            )
        auditoria.error("CAMARA_DESCONECTADA fuente=%s", estado["fuente"])
    notificar(estado)
    return estado


# Un hueco mayor entre latidos (motor caído o detenido) no cuenta como operativo.
MAX_HUECO_LATIDO_S = 10.0


def acumular_disponibilidad(
    turno: LoteTurno, camara: str, ahora: datetime | None = None
) -> DisponibilidadTurno:
    """KPI 3: suma el tiempo entre latidos consecutivos con la cámara conectada."""
    ahora = ahora or timezone.now()
    disp, _ = DisponibilidadTurno.objects.get_or_create(turno=turno)
    if disp.ultimo_latido is not None and disp.ultimo_estado == "conectada" and camara == "conectada":
        hueco = (ahora - disp.ultimo_latido).total_seconds()
        if 0 < hueco <= MAX_HUECO_LATIDO_S:
            disp.segundos_operativos += hueco
    disp.ultimo_latido = ahora
    disp.ultimo_estado = camara
    disp.save()
    return disp


def desconexiones_camara(turno: LoteTurno) -> int:
    return (
        DisponibilidadTurno.objects.filter(turno=turno).values_list("desconexiones_camara", flat=True).first()
        or 0
    )


def disponibilidad_pct(turno: LoteTurno, ahora: datetime | None = None) -> float | None:
    """Disponibilidad (%) = tiempo operativo de la estación / duración del turno × 100."""
    # Consulta directa: la relación inversa puede estar en caché sin el registro.
    operativo = (
        DisponibilidadTurno.objects.filter(turno=turno).values_list("segundos_operativos", flat=True).first()
    )
    if operativo is None:
        return None
    fin = turno.fecha_cierre or ahora or timezone.now()
    duracion = (fin - turno.fecha_inicio).total_seconds()
    if duracion <= 0:
        return None
    return round(min(100.0, operativo * 100.0 / duracion), 1)


def registrar_latencia(id_filete: str, ts_captura_ms: float, ts_render_ms: float) -> float:
    """KPI 2: T_total = t_alerta_dashboard - t_captura_cámara (en ms).

    Se guarda en el registro del filete (la primera pantalla que lo muestra)
    y en logs/latencias.csv.
    """
    latencia = float(ts_render_ms) - float(ts_captura_ms)
    try:
        SeguimientoDefecto.objects.filter(
            filete_id=uuid.UUID(str(id_filete)), latencia_ms__isnull=True
        ).update(latencia_ms=round(latencia, 1))
    except ValueError:
        pass
    log_latencia.info(
        "%s,%s,%.0f,%.0f,%.1f",
        timezone.now().isoformat(),
        id_filete,
        ts_captura_ms,
        ts_render_ms,
        latencia,
    )
    return latencia


TIEMPO_REACCION_MAX_MS = 10 * 60 * 1000


@transaction.atomic
def registrar_retiro(usuario: Usuario, id_filete, tiempo_reaccion_ms=None) -> SeguimientoDefecto:
    """El operario confirma que retiró de la cinta la pieza defectuosa (Proceso 2, paso 4)."""
    if not usuario.tiene_rol_minimo(NombreRol.OPERARIO):
        raise PermissionError("La cuenta debe estar habilitada para confirmar retiros.")
    try:
        filete = RegistroFilete.objects.get(pk=uuid.UUID(str(id_filete)))
    except (ValueError, RegistroFilete.DoesNotExist) as exc:
        raise ErrorNegocio("La pieza indicada no existe.") from exc
    if filete.resultado != ResultadoFilete.DEFECTUOSO:
        raise ErrorNegocio("Solo se confirman retiros de piezas defectuosas.")
    seguimiento, _ = SeguimientoDefecto.objects.select_for_update().get_or_create(filete=filete)
    if seguimiento.retirado_en is not None:
        return seguimiento
    reaccion = None
    if tiempo_reaccion_ms is not None:
        try:
            reaccion = float(tiempo_reaccion_ms)
        except (TypeError, ValueError):
            reaccion = None
        if reaccion is not None and not 0 <= reaccion <= TIEMPO_REACCION_MAX_MS:
            reaccion = None
    seguimiento.retirado_en = timezone.now()
    seguimiento.retirado_por = usuario
    seguimiento.tiempo_reaccion_ms = round(reaccion, 1) if reaccion is not None else None
    seguimiento.save(update_fields=["retirado_en", "retirado_por", "tiempo_reaccion_ms"])
    filete.alertas.filter(estado=EstadoAlerta.ACTIVA).update(estado=EstadoAlerta.ATENDIDA)
    auditoria.info(
        "RETIRO_PIEZA filete=%s reaccion_ms=%s usuario=%s",
        filete.id_filete,
        seguimiento.tiempo_reaccion_ms,
        usuario.id_usuario,
    )
    notificar_al_confirmar(
        {
            "evento": "retiro",
            "id_filete": str(filete.id_filete),
            "tiempo_reaccion_ms": seguimiento.tiempo_reaccion_ms,
            "usuario": usuario.username,
            "panel": panel_turno(filete.id_turno),
        }
    )
    return seguimiento


# ---------------------------------------------------------------------------
# Panel didáctico de indicadores (Dashboard, trazabilidad y reportes)
# ---------------------------------------------------------------------------

CUMPLE, EN_RIESGO, NO_CUMPLE, SIN_DATOS = "cumple", "riesgo", "no_cumple", "sin_datos"
ETIQUETA_ESTADO = {
    CUMPLE: "Cumple la meta",
    EN_RIESGO: "Cerca del límite",
    NO_CUMPLE: "Fuera de la meta",
    SIN_DATOS: "Aún sin datos",
}


def _num(valor: float, decimales: int = 1) -> str:
    """Formato chileno: coma decimal y punto de miles."""
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _tarjeta(clave, titulo, kpi, valor, unidad, meta, estado, barra, marca, explicacion, formula) -> dict:
    return {
        "clave": clave,
        "titulo": titulo,
        "kpi": kpi,
        "valor": valor,
        "unidad": unidad,
        "meta": meta,
        "estado": estado,
        "estado_texto": ETIQUETA_ESTADO[estado],
        # Posición (0-100) del relleno y de la marca de la meta en el medidor.
        "barra": round(max(0.0, min(100.0, barra)), 1),
        "marca": round(max(0.0, min(100.0, marca)), 1),
        "explicacion": explicacion,
        "formula": formula,
    }


def tarjeta_merma(stats: dict, min_filetes: int) -> dict:
    total, defectuosos, tasa, umbral = (
        stats["total"],
        stats["defectuosos"],
        stats["tasa_merma"],
        stats["umbral_merma"],
    )
    escala = umbral * 2 or 1
    if total == 0:
        estado = SIN_DATOS
        explicacion = "Todavía no se inspecciona ningún filete en este turno."
    else:
        de_cada_100 = _num(tasa, 1)
        explicacion = (
            f"De cada 100 filetes inspeccionados, {de_cada_100} se descartan por algún defecto. "
            f"Si supera el {_num(umbral, 1)} %, el supervisor debe revisar la fileteadora."
        )
        if tasa > umbral:
            estado = NO_CUMPLE if total >= min_filetes else EN_RIESGO
        elif tasa > umbral * 0.75:
            estado = EN_RIESGO
        else:
            estado = CUMPLE
        if total < min_filetes:
            explicacion += f" La alerta se activa desde los {min_filetes} filetes (van {total})."
    return _tarjeta(
        "merma",
        "Merma del turno",
        "KPI 4",
        _num(tasa, 1) if total else "—",
        "%",
        f"Meta: bajo {_num(umbral, 1)} %",
        estado,
        tasa / escala * 100,
        50,
        explicacion,
        f"Defectuosos ÷ inspeccionados × 100 = {defectuosos} ÷ {total} × 100",
    )


def tarjeta_latencia(ind: dict) -> dict:
    p95, n = ind["latencia_p95_ms"], ind["mediciones_latencia"]
    if p95 is None:
        estado, valor = SIN_DATOS, "—"
        explicacion = "Se mide cuando aparece la primera alerta de defecto en una pantalla."
    else:
        estado = CUMPLE if p95 < 1000 else EN_RIESGO if p95 < 2000 else NO_CUMPLE
        valor = _num(p95 / 1000, 2)
        margen = max(0.0, 3.0 - p95 / 1000)
        explicacion = (
            f"La alerta aparece {valor} s después de que la cámara capta la pieza "
            f"(en 95 de cada 100 casos). Al operario le quedan {_num(margen, 1)} s de los 3 s de tránsito."
        )
    return _tarjeta(
        "latencia",
        "Rapidez de la alerta",
        "KPI 2",
        valor,
        "s",
        "Meta: menos de 1 s",
        estado,
        (p95 or 0) / 2000 * 100,
        50,
        explicacion,
        f"Hora en pantalla − hora de captura (percentil 95 de {_plural(n, 'medición', 'mediciones')})",
    )


def tarjeta_retiro(ind: dict) -> dict:
    total, retirados, tasa, reaccion = (
        ind["defectuosos"],
        ind["retirados"],
        ind["tasa_retiro"],
        ind["reaccion_promedio_s"],
    )
    if not total:
        estado, valor = SIN_DATOS, "—"
        explicacion = "Cuando se detecte una pieza defectuosa, el operario confirma su retiro en la alerta."
    else:
        valor = _num(tasa, 0)
        if tasa >= 90 and (reaccion is None or reaccion <= 2):
            estado = CUMPLE
        elif tasa >= 70:
            estado = EN_RIESGO
        else:
            estado = NO_CUMPLE
        piezas = _plural(total, "pieza defectuosa", "piezas defectuosas")
        explicacion = f"Se confirmó el retiro de {retirados} de {piezas}"
        explicacion += (
            f", en {_num(reaccion, 1)} s en promedio desde la alerta." if reaccion is not None else "."
        )
    return _tarjeta(
        "retiro",
        "Piezas defectuosas retiradas",
        "Prueba UAT",
        valor,
        "%",
        "Meta: 90 % o más, en 2 s",
        estado,
        tasa or 0,
        90,
        explicacion,
        f"Retiros confirmados ÷ piezas defectuosas × 100 = {retirados} ÷ {total} × 100",
    )


def tarjeta_disponibilidad(ind: dict) -> dict:
    pct, fallas = ind["disponibilidad_pct"], ind["fallas_camara"]
    if pct is None:
        estado, valor = SIN_DATOS, "—"
        explicacion = (
            "Se calcula con las señales que envía el motor de visión cada 2 s mientras hay un turno abierto."
        )
    else:
        estado = CUMPLE if pct >= 98.5 else EN_RIESGO if pct >= 95 else NO_CUMPLE
        valor = _num(pct, 1)
        explicacion = (
            f"La cámara y el motor de visión estuvieron operativos el {valor} % del tiempo del turno"
            f" ({_plural(fallas, 'desconexión', 'desconexiones')} de cámara)."
        )
    return _tarjeta(
        "disponibilidad",
        "Disponibilidad de la estación",
        "KPI 3",
        valor,
        "%",
        "Meta: 98,5 % o más",
        estado,
        # Escala 90-100 % para que las diferencias pequeñas se vean.
        ((pct or 90) - 90) * 10,
        85,
        explicacion,
        "Tiempo con cámara conectada ÷ duración del turno × 100",
    )


def tarjeta_plantilla() -> dict:
    """Tarjeta vacía que el Dashboard clona cuando llega un indicador nuevo."""
    return _tarjeta("", "", "", "—", "", "", SIN_DATOS, 0, 0, "", "")


def estado_linea(turno: LoteTurno | None, stats: dict | None, tarjetas: list[dict]) -> dict:
    """Titular de la franja de estado: lo primero que lee el operario."""
    if turno is None:
        return {
            "nivel": "neutro",
            "titulo": "Línea detenida",
            "detalle": (
                "No hay un turno abierto: el sistema no registra filetes hasta que el supervisor abra uno."
            ),
        }
    merma = next(t for t in tarjetas if t["clave"] == "merma")
    pendientes = turno.alertas.filter(tipo_alerta=TipoAlerta.MERMA, medida_correctiva__isnull=True).exists()
    total = stats["total"]
    inspeccionados = _plural(total, "filete inspeccionado", "filetes inspeccionados")
    resumen = f"{inspeccionados}, {stats['defectuosos']} con defectos."
    if pendientes or merma["estado"] == NO_CUMPLE:
        return {
            "nivel": "alerta",
            "titulo": "Merma crítica",
            "detalle": (
                f"La merma llegó a {merma['valor']} % y supera la meta. Revise la fileteadora. {resumen}"
            ),
        }
    if merma["estado"] == EN_RIESGO:
        minimo = ParametroOperacion.actual().min_filetes_merma
        if total < minimo:
            return {
                "nivel": "aviso",
                "titulo": "Merma en observación",
                "detalle": (
                    f"La merma va en {merma['valor']} %, pero se evalúa desde los {minimo} filetes. {resumen}"
                ),
            }
        return {
            "nivel": "aviso",
            "titulo": "Merma cerca del límite",
            "detalle": f"La merma va en {merma['valor']} %. {resumen}",
        }
    if total == 0:
        return {
            "nivel": "ok",
            "titulo": "Línea lista",
            "detalle": "Turno abierto. Esperando el primer filete frente a la cámara.",
        }
    return {
        "nivel": "ok",
        "titulo": "Línea en control",
        "detalle": f"La merma va en {merma['valor']} %, dentro de la meta. {resumen}",
    }


def panel_turno(turno: LoteTurno | None, stats: dict | None = None) -> dict:
    """Estado de la línea y tarjetas de indicadores explicadas en lenguaje simple."""
    if turno is None:
        return {"estado": estado_linea(None, None, []), "tarjetas": []}
    stats = stats or estadisticas_turno(turno)
    ind = indicadores_turno(turno)
    tarjetas = [
        tarjeta_merma(stats, ParametroOperacion.actual().min_filetes_merma),
        tarjeta_latencia(ind),
        tarjeta_retiro(ind),
        tarjeta_disponibilidad(ind),
    ]
    return {"estado": estado_linea(turno, stats, tarjetas), "tarjetas": tarjetas}


ETIQUETA_DEFECTO = {clase.value: clase.label for clase in ClaseDefecto}


def defectos_por_tipo(por_clase: dict) -> list[dict]:
    """Defectos ordenados de mayor a menor (barras horizontales de un solo color)."""
    maximo = max(por_clase.values(), default=0) or 1
    filas = [
        {
            "clase": clase,
            "etiqueta": ETIQUETA_DEFECTO.get(clase, clase),
            "n": n,
            "ancho": round(n * 100 / maximo, 1),
        }
        for clase, n in por_clase.items()
    ]
    return sorted(filas, key=lambda f: (-f["n"], f["etiqueta"]))


def serie_merma(turno: LoteTurno, puntos: int = 120) -> list[dict]:
    """Merma acumulada a lo largo del turno (para el gráfico de evolución)."""
    resultados = list(
        turno.filetes.order_by("timestamp_captura").values_list("timestamp_captura", "resultado")
    )
    if not resultados:
        return []
    paso = max(1, len(resultados) // puntos)
    serie, defectuosos = [], 0
    for i, (instante, resultado) in enumerate(resultados, start=1):
        defectuosos += resultado == ResultadoFilete.DEFECTUOSO
        if i % paso == 0 or i == len(resultados):
            serie.append(
                {
                    "n": i,
                    "hora": timezone.localtime(instante).strftime("%H:%M:%S"),
                    "tasa": round(defectuosos * 100.0 / i, 2),
                }
            )
    return serie


def metricas_modelo() -> dict | None:
    """KPI 1: resultado de la última evaluación del modelo (vision/modelos/metricas.json)."""
    ruta = settings.BFISH["METRICAS_MODELO"]
    try:
        import json

        datos = json.loads(ruta.read_text(encoding="utf-8"))
        return {
            "map50": round(float(datos["mAP50"]) * 100, 1),
            "recall": round(float(datos["recall"]) * 100, 1),
            "precision": round(float(datos.get("precision", 0)) * 100, 1),
            "inferencia_ms": round(float(datos.get("inferencia_ms_p95", 0)), 1),
            "imagenes": int(datos.get("imagenes", 0)),
            "conjunto": datos.get("conjunto", "validación"),
        }
    except (OSError, ValueError, KeyError, TypeError):
        return None
