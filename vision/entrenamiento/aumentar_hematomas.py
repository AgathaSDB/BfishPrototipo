"""Aumento de datos: hematomas sintéticos sobre filetes reales (clase "hematoma").

LaksData trae solo 11 manchas de sangre etiquetadas, insuficientes para que
YOLOv8 aprenda la clase. Este script toma fotos de ENTRENAMIENTO sin defectos y
pinta de 1 a 3 hematomas por filete, imitando las manchas reales del dataset:
tono púrpura a rojo oscuro, bordes difusos, formas irregulares o alargadas y
tamaños de 20 a 90 px (en imágenes de 640x480). La textura del músculo se
conserva porque la mancha se aplica como mezcla multiplicativa.

Las imágenes se guardan como copias nuevas (prefijo laks_hem_) solo en
images/train; la validación sigue siendo 100 % real. Documentar en la tesis
que estas imágenes son sintéticas.

Uso:
    python vision/entrenamiento/aumentar_hematomas.py --dataset datasets/laksdata_yolo --cantidad 150
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from preparar_laksdata import caja_filete  # noqa: E402

CLASE_HEMATOMA = 1
PREFIJO = "laks_hem_"


def forma_irregular(
    rng: random.Random, alto: int, ancho: int, cx: float, cy: float, rx: float, ry: float, angulo: float
) -> np.ndarray:
    """Mancha irregular: unión de elipses desplazadas + ruido, con borde difuso."""
    mascara = np.zeros((alto, ancho), np.float32)
    for _ in range(rng.randint(2, 5)):
        dx, dy = rng.uniform(-0.45, 0.45) * rx, rng.uniform(-0.45, 0.45) * ry
        ex, ey = rx * rng.uniform(0.45, 0.9), ry * rng.uniform(0.45, 0.9)
        cv2.ellipse(
            mascara,
            (int(cx + dx), int(cy + dy)),
            (max(2, int(ex)), max(2, int(ey))),
            angulo + rng.uniform(-25, 25),
            0,
            360,
            1.0,
            -1,
        )
    ruido = np.random.default_rng(rng.randint(0, 10**9)).random((alto, ancho)).astype(np.float32)
    ruido = cv2.GaussianBlur(ruido, (0, 0), max(1.5, min(rx, ry) * 0.25))
    ruido = (ruido - ruido.min()) / (ruido.max() - ruido.min() + 1e-6)
    mascara *= 0.55 + 0.9 * ruido
    sigma = max(1.5, min(rx, ry) * rng.uniform(0.25, 0.45))
    mascara = cv2.GaussianBlur(mascara, (0, 0), sigma)
    return np.clip(mascara / (mascara.max() + 1e-6), 0, 1)


def pintar_hematoma(img: np.ndarray, interior: np.ndarray, rng: random.Random):
    """Pinta un hematoma dentro del filete. Devuelve (imagen, caja) o (img, None)."""
    ys, xs = np.nonzero(interior)
    if len(xs) == 0:
        return img, None
    i = rng.randrange(len(xs))
    cx, cy = float(xs[i]), float(ys[i])
    if rng.random() < 0.25:  # hematoma alargado (estría de sangre)
        rx, ry = rng.uniform(16, 40), rng.uniform(3, 8)
    else:
        rx, ry = rng.uniform(9, 30), rng.uniform(8, 24)
    alfa = forma_irregular(rng, *img.shape[:2], cx, cy, rx, ry, rng.uniform(-40, 40))
    alfa *= rng.uniform(0.45, 0.92) * (interior > 0)
    # Factores multiplicativos BGR: oscurece y lleva el salmón hacia púrpura/rojo oscuro.
    tinte = np.array([rng.uniform(0.70, 1.00), rng.uniform(0.28, 0.48), rng.uniform(0.38, 0.62)], np.float32)
    salida = img.astype(np.float32) * (1 - alfa[..., None] * (1 - tinte))
    zona = alfa > 0.22
    if zona.sum() < 40:
        return img, None
    y, x = np.nonzero(zona)
    caja = (int(x.min()), int(y.min()), int(x.max()) + 1, int(y.max()) + 1)
    if caja[2] - caja[0] < 10 or caja[3] - caja[1] < 8:
        return img, None
    return np.clip(salida, 0, 255).astype(np.uint8), caja


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Hematomas sintéticos para entrenamiento (Bfish)")
    p.add_argument("--dataset", default="datasets/laksdata_yolo")
    p.add_argument("--cantidad", type=int, default=150)
    p.add_argument("--max-por-filete", type=int, default=3)
    p.add_argument("--vistas-previas", type=int, default=24)
    p.add_argument("--semilla", type=int, default=7)
    args = p.parse_args(argv)

    base = Path(args.dataset)
    imgs_train, lbls_train = base / "images" / "train", base / "labels" / "train"
    for viejo in list(imgs_train.glob(f"{PREFIJO}*")) + list(lbls_train.glob(f"{PREFIJO}*")):
        viejo.unlink()  # el script es repetible: regenera desde cero

    candidatos = []
    for img_path in sorted(imgs_train.glob("laks_color_img_*.jpg")):
        lineas = (lbls_train / f"{img_path.stem}.txt").read_text().split("\n")
        lineas = [ln for ln in lineas if ln.strip()]
        if any(ln.startswith("0 ") for ln in lineas) and all(ln.startswith("0 ") for ln in lineas):
            candidatos.append((img_path, lineas))
    rng = random.Random(args.semilla)
    rng.shuffle(candidatos)

    previas = base / "vista_previa_hematomas"
    previas.mkdir(exist_ok=True)
    for viejo in previas.glob("*.jpg"):
        viejo.unlink()

    generadas, total_hematomas = 0, 0
    for img_path, lineas in candidatos:
        if generadas >= args.cantidad:
            break
        img = cv2.imread(str(img_path))
        alto, ancho = img.shape[:2]
        _, mascara = caja_filete(img, laboratorio=False, con_mascara=True)
        if mascara is None:
            continue
        interior = cv2.erode(mascara, np.ones((25, 25), np.uint8))
        nuevas = []
        for _ in range(rng.randint(1, args.max_por_filete)):
            img, caja = pintar_hematoma(img, interior, rng)
            if caja is None:
                continue
            x1, y1, x2, y2 = caja
            nuevas.append(
                f"{CLASE_HEMATOMA} {(x1 + x2) / 2 / ancho:.6f} {(y1 + y2) / 2 / alto:.6f} "
                f"{(x2 - x1) / ancho:.6f} {(y2 - y1) / alto:.6f}"
            )
        if not nuevas:
            continue
        nombre = f"{PREFIJO}{img_path.stem.removeprefix('laks_')}"
        cv2.imwrite(str(imgs_train / f"{nombre}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
        (lbls_train / f"{nombre}.txt").write_text("\n".join(lineas + nuevas) + "\n")
        if generadas < args.vistas_previas:
            vista = img.copy()
            for ln in nuevas:
                _, cx, cy, w, h = map(float, ln.split())
                cv2.rectangle(
                    vista,
                    (int((cx - w / 2) * ancho), int((cy - h / 2) * alto)),
                    (int((cx + w / 2) * ancho), int((cy + h / 2) * alto)),
                    (0, 0, 255),
                    1,
                )
            cv2.imwrite(str(previas / f"{nombre}.jpg"), np.hstack([img, vista]))
        generadas += 1
        total_hematomas += len(nuevas)

    for cache in base.glob("labels/*.cache"):
        cache.unlink()  # obliga a Ultralytics a releer las etiquetas
    print(f"Imágenes sintéticas: {generadas}  |  hematomas pintados: {total_hematomas}")
    print(f"Vistas previas (original | con caja) en {previas}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
