"""Generación de reportes históricos auditables en CSV y PDF (meta < 3 s)."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, time

from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from .models import ClaseDefecto, LoteTurno, ResultadoFilete, TipoAlerta

COLUMNAS_CLASE = {
    ClaseDefecto.HEMATOMA: "n_hematoma",
    ClaseDefecto.ESPINA: "n_espina",
    ClaseDefecto.CORTE: "n_corte",
    ClaseDefecto.DESCOLORACION: "n_descoloracion",
}


def _conteo_clase(clase: str) -> Count:
    return Count(
        "filetes",
        filter=Q(filetes__resultado=ResultadoFilete.DEFECTUOSO, filetes__clase_defecto=clase),
        distinct=True,
    )


def turnos_en_rango(desde: date | None, hasta: date | None) -> QuerySet:
    """Turnos del periodo con todas las métricas agregadas en una consulta."""
    qs = LoteTurno.objects.select_related("id_usuario", "id_config")
    tz = timezone.get_current_timezone()
    if desde:
        qs = qs.filter(fecha_inicio__gte=timezone.make_aware(datetime.combine(desde, time.min), tz))
    if hasta:
        qs = qs.filter(fecha_inicio__lte=timezone.make_aware(datetime.combine(hasta, time.max), tz))
    anotaciones = {
        "n_total": Count("filetes", distinct=True),
        "n_defectuosos": Count(
            "filetes", filter=Q(filetes__resultado=ResultadoFilete.DEFECTUOSO), distinct=True
        ),
        "n_alertas_merma": Count("alertas", filter=Q(alertas__tipo_alerta=TipoAlerta.MERMA), distinct=True),
        "n_retirados": Count(
            "filetes",
            filter=Q(
                filetes__resultado=ResultadoFilete.DEFECTUOSO,
                filetes__seguimiento__retirado_en__isnull=False,
            ),
            distinct=True,
        ),
    }
    anotaciones.update({col: _conteo_clase(clase) for clase, col in COLUMNAS_CLASE.items()})
    return qs.annotate(**anotaciones).order_by("-fecha_inicio")


def tasa(turno) -> float:
    return round(turno.n_defectuosos * 100.0 / turno.n_total, 2) if turno.n_total else 0.0


def resumen_periodo(turnos) -> dict:
    total = sum(t.n_total for t in turnos)
    defectuosos = sum(t.n_defectuosos for t in turnos)
    por_clase = {clase.label: sum(getattr(t, col) for t in turnos) for clase, col in COLUMNAS_CLASE.items()}
    return {
        "turnos": len(turnos),
        "total": total,
        "defectuosos": defectuosos,
        "tasa_merma": round(defectuosos * 100.0 / total, 2) if total else 0.0,
        "alertas_merma": sum(t.n_alertas_merma for t in turnos),
        "retirados": sum(t.n_retirados for t in turnos),
        "tasa_retiro": round(sum(t.n_retirados for t in turnos) * 100.0 / defectuosos, 1)
        if defectuosos
        else None,
        "por_clase": por_clase,
    }


def _fmt(dt: datetime | None) -> str:
    return timezone.localtime(dt).strftime("%d-%m-%Y %H:%M") if dt else "En curso"


ENCABEZADO_CSV = [
    "id_turno",
    "codigo_lote",
    "nombre_turno",
    "estado",
    "fecha_inicio",
    "fecha_cierre",
    "responsable",
    "id_config",
    "total_filetes",
    "defectuosos",
    "tasa_merma_pct",
    "hematoma",
    "espina",
    "anomalia_corte",
    "descoloracion",
    "alertas_merma",
    "retiros_confirmados",
    "merma_balanza_kg",
]


def _kg(valor) -> str:
    return f"{valor:.2f}".replace(".", ",") if valor is not None else ""


def generar_csv(turnos) -> str:
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";")
    escritor.writerow(ENCABEZADO_CSV)
    for t in turnos:
        escritor.writerow(
            [
                t.id_turno,
                t.codigo_lote,
                t.nombre_turno,
                t.estado,
                _fmt(t.fecha_inicio),
                _fmt(t.fecha_cierre),
                t.id_usuario.username,
                t.id_config_id,
                t.n_total,
                t.n_defectuosos,
                f"{tasa(t):.2f}".replace(".", ","),
                t.n_hematoma,
                t.n_espina,
                t.n_corte,
                t.n_descoloracion,
                t.n_alertas_merma,
                t.n_retirados,
                _kg(t.merma_balanza_kg),
            ]
        )
    return salida.getvalue()


def generar_csv_detalle(turno: LoteTurno) -> str:
    """Trazabilidad filete a filete de un turno (ISO 9001, cláusula 7.5)."""
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";")
    escritor.writerow(
        [
            "id_filete",
            "id_turno",
            "id_track",
            "timestamp_captura",
            "resultado",
            "clase_defecto",
            "confianza_yolo",
            "evidencia",
            "latencia_ms",
            "retirado_en",
            "tiempo_reaccion_ms",
        ]
    )
    filetes = turno.filetes.select_related("seguimiento").order_by("timestamp_captura")
    for f in filetes.iterator(chunk_size=2000):
        s = getattr(f, "seguimiento", None)
        retiro = ""
        if s and s.retirado_en:
            retiro = timezone.localtime(s.retirado_en).isoformat(timespec="seconds")
        escritor.writerow(
            [
                f.id_filete,
                turno.id_turno,
                f.id_track,
                timezone.localtime(f.timestamp_captura).isoformat(timespec="milliseconds"),
                f.resultado,
                f.clase_defecto or "",
                f"{f.confianza_yolo:.3f}",
                s.evidencia.name if s and s.evidencia else "",
                f"{s.latencia_ms:.0f}" if s and s.latencia_ms is not None else "",
                retiro,
                f"{s.tiempo_reaccion_ms:.0f}" if s and s.tiempo_reaccion_ms is not None else "",
            ]
        )
    return salida.getvalue()


def generar_pdf(turnos, desde: date | None, hasta: date | None, usuario: str) -> bytes:
    """Reporte PDF de calidad por turno con ReportLab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title="Reporte de calidad - Procesadora Bfish",
    )
    estilos = getSampleStyleSheet()
    resumen = resumen_periodo(turnos)
    periodo = f"{desde or 'inicio'} a {hasta or 'hoy'}"
    elementos = [
        Paragraph("Procesadora Bfish — Reporte de Control de Calidad", estilos["Title"]),
        Paragraph(
            f"Línea de producción primaria · Periodo: {periodo} · Generado por {usuario} el "
            f"{timezone.localtime():%d-%m-%Y %H:%M}",
            estilos["Normal"],
        ),
        Spacer(1, 0.4 * cm),
        Paragraph(
            f"<b>Turnos:</b> {resumen['turnos']} &nbsp; <b>Filetes inspeccionados:</b> "
            f"{resumen['total']} &nbsp; <b>Defectuosos:</b> {resumen['defectuosos']} &nbsp; "
            f"<b>Tasa de merma:</b> {resumen['tasa_merma']:.2f}% (meta &lt; 2,0%) &nbsp; "
            f"<b>Alertas de merma crítica:</b> {resumen['alertas_merma']} &nbsp; "
            f"<b>Retiro confirmado de piezas defectuosas:</b> "
            f"{resumen['retirados']} de {resumen['defectuosos']}"
            + (
                f" ({resumen['tasa_retiro']:.1f}%, meta 90% o más)"
                if resumen["tasa_retiro"] is not None
                else ""
            ),
            estilos["Normal"],
        ),
        Spacer(1, 0.4 * cm),
    ]
    filas = [
        [
            "Turno",
            "Lote",
            "Nombre",
            "Inicio",
            "Cierre",
            "Resp.",
            "Total",
            "Defect.",
            "Merma %",
            "Hemat.",
            "Espina",
            "Corte",
            "Descol.",
            "Alertas",
        ]
    ]
    for t in turnos:
        filas.append(
            [
                t.id_turno,
                t.codigo_lote,
                t.nombre_turno[:22],
                _fmt(t.fecha_inicio),
                _fmt(t.fecha_cierre),
                t.id_usuario.username,
                t.n_total,
                t.n_defectuosos,
                f"{tasa(t):.2f}",
                t.n_hematoma,
                t.n_espina,
                t.n_corte,
                t.n_descoloracion,
                t.n_alertas_merma,
            ]
        )
    tabla = Table(filas, repeatRows=1)
    estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0b3954")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f5f7")]),
        ("ALIGN", (6, 1), (-1, -1), "RIGHT"),
    ]
    for i, t in enumerate(turnos, start=1):
        if tasa(t) > float(t.id_config.umbral_merma_pct):
            estilo.append(("TEXTCOLOR", (8, i), (8, i), colors.HexColor("#c0392b")))
    tabla.setStyle(TableStyle(estilo))
    elementos.append(tabla)
    elementos.append(Spacer(1, 0.4 * cm))
    distribucion = " · ".join(f"{k}: {v}" for k, v in resumen["por_clase"].items())
    elementos.append(Paragraph(f"<b>Distribución de defectos:</b> {distribucion}", estilos["Normal"]))
    doc.build(elementos)
    return buffer.getvalue()
