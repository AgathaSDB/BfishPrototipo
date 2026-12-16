"""CP-05: seguimiento con ByteTrack y error de conteo.

1. Genera un video simulado (OpenCV) de filetes que cruzan el encuadre a
   velocidad constante, a 9 fps, sobre un fondo tipo cinta. Los filetes son
   recortes de las imágenes de validación del dataset (Dataset_Salmon /
   LaksData), recortados con su etiqueta de clase "filete".
2. Ejecuta model.track(source=video, tracker="bytetrack.yaml", persist=True)
   y cuenta los identificadores únicos cuyo centro cruza una línea virtual
   vertical en la mitad del encuadre.
3. Calcula el error de conteo |contadas - reales| / reales.

Parámetros por defecto: 1280x720 px, 9 fps, 210 piezas, cinta de 1,2 m de
ancho visible a 0,5 m/s (59,3 px por fotograma), piezas de 0,35 m y
separación de 0,25 m entre piezas.

Salida en evidencias/CP-05: generador (este script), sim.mp4, muestra.jpg,
video.json (cómo se generó), conteo.csv (cada cruce), pistas.csv (cada detección
seguida, para diagnosticar identificadores) y resultado.json.
"""

import argparse
import csv
import json
import os
import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np

RAIZ = Path(__file__).resolve().parents[2]


def recortes_filete(dataset: Path, limite: int) -> list[np.ndarray]:
    """Recorta el filete (clase 0) de cada imagen de validación."""
    salida = []
    for img_path in sorted((dataset / "images" / "val").glob("*.jpg")):
        etiqueta = dataset / "labels" / "val" / f"{img_path.stem}.txt"
        if not etiqueta.exists():
            continue
        lineas = [fila.split() for fila in etiqueta.read_text().splitlines() if fila.strip()]
        filete = next((fila for fila in lineas if fila[0] == "0"), None)
        if filete is None:
            continue
        img = cv2.imread(str(img_path))
        h, w = img.shape[:2]
        cx, cy, bw, bh = (float(v) for v in filete[1:5])
        x1, y1 = int((cx - bw / 2) * w), int((cy - bh / 2) * h)
        x2, y2 = int((cx + bw / 2) * w), int((cy + bh / 2) * h)
        recorte = img[max(0, y1) : min(h, y2), max(0, x1) : min(w, x2)]
        if recorte.size:
            salida.append(recorte)
        if len(salida) >= limite:
            break
    return salida


def fondo_cinta(ancho: int, alto: int) -> np.ndarray:
    fondo = np.full((alto, ancho, 3), (120, 96, 54), np.uint8)  # azul de cinta (BGR)
    for y in range(0, alto, 18):
        cv2.line(fondo, (0, y), (ancho, y), (104, 82, 46), 2)
    for x in range(0, ancho, 18):
        cv2.line(fondo, (x, 0), (x, alto), (110, 88, 50), 1)
    cv2.rectangle(fondo, (0, 0), (ancho, 40), (150, 150, 150), -1)  # bordes laterales metálicos
    cv2.rectangle(fondo, (0, alto - 40), (ancho, alto), (150, 150, 150), -1)
    return fondo


def generar(args, salida: Path) -> dict:
    rng = random.Random(args.semilla)
    recortes = recortes_filete(Path(args.dataset), 1000)
    if not recortes:
        raise SystemExit("No se encontraron imágenes con etiqueta de filete en el split val.")
    px_por_m = args.ancho / args.metros_visibles
    v_px = args.velocidad_m_s * px_por_m / args.fps
    largo_px = int(args.largo_pieza_m * px_por_m)
    paso_px = largo_px + args.separacion_m * px_por_m
    piezas = []
    for i in range(args.piezas):
        rec = recortes[i % len(recortes)]
        escala = largo_px / rec.shape[1]
        alto_p = max(20, int(rec.shape[0] * escala))
        alto_p = min(alto_p, args.alto - 120)
        img = cv2.resize(rec, (largo_px, alto_p), interpolation=cv2.INTER_AREA)
        y = rng.randint(60, args.alto - 60 - alto_p)
        piezas.append({"img": img, "x0": -largo_px - i * paso_px, "y": y})
    total_px = piezas[-1]["x0"] * -1 + args.ancho + largo_px
    fotogramas = int(np.ceil(total_px / v_px)) + 2
    fondo = fondo_cinta(args.ancho, args.alto)
    codec = cv2.VideoWriter_fourcc(*"mp4v")
    video = cv2.VideoWriter(str(salida / "sim.mp4"), codec, args.fps, (args.ancho, args.alto))
    for f in range(fotogramas):
        cuadro = fondo.copy()
        desplazamiento = f * v_px
        for p in piezas:
            x = int(p["x0"] + desplazamiento)
            if x >= args.ancho or x + p["img"].shape[1] <= 0:
                continue
            a, b = max(0, x), min(args.ancho, x + p["img"].shape[1])
            cuadro[p["y"] : p["y"] + p["img"].shape[0], a:b] = p["img"][:, a - x : b - x]
        if f == fotogramas // 2:
            cv2.imwrite(str(salida / "muestra.jpg"), cuadro)
        video.write(cuadro)
    video.release()
    info = {
        "resolucion": f"{args.ancho}x{args.alto}",
        "fps": args.fps,
        "piezas_reales": args.piezas,
        "fotogramas": fotogramas,
        "duracion_s": round(fotogramas / args.fps, 1),
        "velocidad_cinta_m_s": args.velocidad_m_s,
        "ancho_visible_m": args.metros_visibles,
        "velocidad_px_por_fotograma": round(v_px, 2),
        "largo_pieza_m": args.largo_pieza_m,
        "separacion_entre_piezas_m": args.separacion_m,
        "recortes_distintos_usados": min(len(recortes), args.piezas),
        "origen_imagenes": f"{args.dataset}/images/val (clase filete)",
        "semilla": args.semilla,
    }
    (salida / "video.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    return info


def contar(args, salida: Path, info: dict) -> dict:
    import torch
    from ultralytics import YOLO

    modelo = YOLO(args.pesos)
    linea_x = args.ancho / 2
    previo: dict[int, float] = {}
    contados: dict[int, int] = {}
    ids_vistos: set[int] = set()
    filas = []
    pistas = []  # cada detección seguida: fotograma, id, centro (diagnóstico de IDs extra)
    t0 = time.perf_counter()
    dispositivo = args.dispositivo if torch.cuda.is_available() else "cpu"
    for f, r in enumerate(
        modelo.track(
            source=str(salida / "sim.mp4"),
            tracker="bytetrack.yaml",
            persist=True,
            stream=True,
            classes=[0],
            device=dispositivo,
            verbose=False,
        )
    ):
        if r.boxes is None or r.boxes.id is None:
            continue
        for caja, tid in zip(r.boxes.xyxy.tolist(), r.boxes.id.int().tolist(), strict=True):
            ids_vistos.add(tid)
            cx = (caja[0] + caja[2]) / 2
            pistas.append(
                [f, tid, round(cx, 1), round((caja[1] + caja[3]) / 2, 1), round(caja[2] - caja[0], 1)]
            )
            if tid in previo and previo[tid] < linea_x <= cx and tid not in contados:
                contados[tid] = f
                filas.append([len(contados), tid, f, round(cx, 1)])
            previo[tid] = cx
    segundos = time.perf_counter() - t0
    with (salida / "conteo.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["n", "track_id", "fotograma_cruce", "centro_x"])
        w.writerows(filas)
    with (salida / "pistas.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["fotograma", "track_id", "centro_x", "centro_y", "ancho_caja"])
        w.writerows(pistas)
    reales = info["piezas_reales"]
    contadas = len(contados)
    resultado = {
        "piezas_reales": reales,
        "piezas_contadas": contadas,
        "error_conteo_pct": round(abs(contadas - reales) / reales * 100, 3),
        "ids_unicos_vistos": len(ids_vistos),
        "ids_extra_sobre_reales": len(ids_vistos) - reales,
        "linea_virtual_x": linea_x,
        "tracker": "bytetrack.yaml (Ultralytics)",
        "pesos": args.pesos,
        "dispositivo": torch.cuda.get_device_name(0) if dispositivo != "cpu" else "cpu",
        "segundos_procesamiento": round(segundos, 1),
        "fps_procesamiento": round(info["fotogramas"] / segundos, 1),
    }
    texto = json.dumps(resultado, indent=2, ensure_ascii=False)
    (salida / "resultado.json").write_text(texto, encoding="utf-8")
    return resultado


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", default=str(RAIZ / "datasets" / "laksdata_yolo"))
    p.add_argument("--pesos", default=str(RAIZ / "vision" / "modelos" / "best.pt"))
    p.add_argument("--salida", default=str(RAIZ / "evidencias" / "CP-05"))
    p.add_argument("--piezas", type=int, default=210)
    p.add_argument("--fps", type=int, default=9)
    p.add_argument("--ancho", type=int, default=1280)
    p.add_argument("--alto", type=int, default=720)
    p.add_argument("--metros-visibles", type=float, default=1.2)
    p.add_argument("--velocidad-m-s", type=float, default=0.5)
    p.add_argument("--largo-pieza-m", type=float, default=0.35)
    p.add_argument("--separacion-m", type=float, default=0.25)
    p.add_argument("--semilla", type=int, default=42)
    p.add_argument("--dispositivo", default="0")
    args = p.parse_args()
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    info = generar(args, salida)
    print(json.dumps(info, indent=2, ensure_ascii=False))
    resultado = contar(args, salida, info)
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    return 0


def mantener_despierto(activo: bool) -> None:
    """Impide que Windows suspenda el equipo durante la prueba (no cambia su configuración)."""
    if os.name == "nt":
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if activo else 0))


if __name__ == "__main__":
    mantener_despierto(True)
    try:
        codigo = main()
    finally:
        mantener_despierto(False)
    sys.exit(codigo)
