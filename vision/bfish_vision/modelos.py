"""Estructuras de datos compartidas por el motor de visión."""

from __future__ import annotations

from dataclasses import dataclass, field

# Nombres de clase del dataset (Roboflow/YOLO) -> dominio de clase_defecto (Anexo 8).
CLASE_FILETE = "filete"
MAPA_DEFECTOS = {
    "hematoma": "Hematoma",
    "espina": "Espina o agalla",
    "anomalia_corte": "Anomalía de corte",
    "descoloracion": "Descoloración",
}
CLASES_DATASET = [CLASE_FILETE, *MAPA_DEFECTOS.keys()]


@dataclass(frozen=True)
class Deteccion:
    """Caja detectada en un fotograma (coordenadas en píxeles x1, y1, x2, y2)."""

    clase: str
    confianza: float
    bbox: tuple[float, float, float, float]
    track_id: int | None = None

    @property
    def centro(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return (x1 + x2) / 2.0, (y1 + y2) / 2.0

    def contiene(self, punto: tuple[float, float]) -> bool:
        x1, y1, x2, y2 = self.bbox
        return x1 <= punto[0] <= x2 and y1 <= punto[1] <= y2


@dataclass
class EstadoTrack:
    """Historial acumulado de un filete mientras recorre el campo visual."""

    track_id: int
    primer_frame: int
    ultimo_frame: int
    centro_x_previo: float
    confianzas_filete: list[float] = field(default_factory=list)
    mejor_defecto: str | None = None
    mejor_confianza_defecto: float = 0.0
    frames_vistos: int = 0
    frames_con_defecto: int = 0
    ultimo_bbox: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    emitido: bool = False

    def registrar_defecto(self, clase: str, confianza: float) -> None:
        if confianza > self.mejor_confianza_defecto:
            self.mejor_defecto = clase
            self.mejor_confianza_defecto = confianza

    @property
    def confianza_filete(self) -> float:
        if not self.confianzas_filete:
            return 0.0
        return sum(self.confianzas_filete) / len(self.confianzas_filete)


@dataclass(frozen=True)
class FileteInspeccionado:
    """Resultado final de un filete, listo para enviarse al backend."""

    id_filete: str
    track_id: int
    timestamp_captura_ms: float
    resultado: str
    clase_defecto: str | None
    confianza_yolo: float
    bbox: tuple[float, float, float, float]
    # Número de pieza único y persistente (id_track de Registro_Filete). El
    # track_id de ByteTrack vuelve a 1 cada vez que el motor o la cámara se
    # reinician, por eso no basta para garantizar UNIQUE (id_turno, id_track).
    id_track: int = 0
    # Fotograma JPEG en base64 con el defecto marcado (solo filetes defectuosos).
    evidencia_jpg: str | None = field(default=None, repr=False)

    def a_payload(self) -> dict:
        payload = {
            "tipo": "inferencia",
            "id_filete": self.id_filete,
            "id_track": self.id_track or self.track_id,
            "track_id": self.track_id,
            "timestamp_captura": round(self.timestamp_captura_ms, 1),
            "resultado": self.resultado,
            "clase_defecto": self.clase_defecto,
            "confianza_yolo": round(self.confianza_yolo, 4),
            "bbox": [round(v, 1) for v in self.bbox],
        }
        if self.evidencia_jpg:
            payload["evidencia_jpg"] = self.evidencia_jpg
        return payload
