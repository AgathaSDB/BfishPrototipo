"""Convierte el dataset público LaksData al formato YOLO del proyecto Bfish.

LaksData (Singh et al., Data in Brief 66, 2026, doi:10.1016/j.dib.2026.112771)
contiene fotos cenitales de filetes de salmón en la cinta de la planta Lerøy
(Noruega). Este script:

1. Convierte las etiquetas VIA (VGG Image Annotator) de manchas a clases Bfish:
   blood -> hematoma, melanin -> descoloracion (belly se descarta: no es defecto).
2. Genera automáticamente la caja de la clase "filete" en todas las imágenes
   mediante segmentación por color (salmón anaranjado sobre cinta azul).
3. Divide train/val (80/20) respetando el split de los autores para las fotos
   con manchas. No genera split de prueba: el KPI 1 debe medirse solo con
   imágenes propias de Bfish (evita data leakage y sesgo de dominio).
4. Crea vistas previas para revisar las etiquetas.

Uso (Windows, desde la raíz del repositorio):
    .venv\\Scripts\\python vision\\entrenamiento\\preparar_laksdata.py ^
        --origen "%USERPROFILE%\\Downloads\\Dataset_Salmon" --destino datasets\\laksdata_yolo
"""

from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

NOMBRES = ["filete", "hematoma", "espina", "anomalia_corte", "descoloracion"]
MAPA_VIA = {"blood": 1, "melanin": 4}  # "belly" se ignora
COLORES = {0: (0, 220, 0), 1: (0, 0, 255), 4: (255, 0, 255)}


# --------------------------------------------------------------------- búsqueda
def buscar_directorio(raiz: Path, patron: str) -> Path | None:
    candidatos = sorted(p for p in raiz.rglob(patron) if p.is_dir())
    return candidatos[0] if candidatos else None


def numero(archivo: Path) -> int:
    m = re.search(r"(\d+)", archivo.stem)
    return int(m.group(1)) if m else -1


# --------------------------------------------------------------------- etiquetas VIA
def leer_via(ruta: Path) -> dict[str, list[tuple[int, list[tuple[int, int]]]]]:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    metadatos = datos.get("_via_img_metadata", datos)
    resultado: dict[str, list] = {}
    for entrada in metadatos.values():
        regiones = entrada.get("regions", [])
        if isinstance(regiones, dict):
            regiones = list(regiones.values())
        lista = []
        for region in regiones:
            etiqueta = next(iter(region.get("region_attributes", {}).values()), "")
            clase = MAPA_VIA.get(str(etiqueta).strip().lower())
            forma = region["shape_attributes"]
            if clase is None:
                continue
            if forma["name"] == "polygon":
                puntos = list(zip(forma["all_points_x"], forma["all_points_y"], strict=True))
            elif forma["name"] == "rect":
                x, y, w, h = forma["x"], forma["y"], forma["width"], forma["height"]
                puntos = [(x, y), (x + w, y + h)]
            else:
                continue
            lista.append((clase, puntos))
        resultado[entrada["filename"]] = lista
    return resultado


# --------------------------------------------------------------------- segmentación del filete
def caja_filete(
    imagen: np.ndarray,
    laboratorio: bool,
    area_min: float = 0.015,
    margen: float = 0.02,
    con_mascara: bool = False,
):
    """Caja (x1, y1, x2, y2) del filete más grande, o None si no hay filete.

    Con con_mascara=True devuelve (caja, máscara rellena del filete).
    """
    hsv = cv2.cvtColor(imagen, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    v_min, s_min = (90, 110) if laboratorio else (160, 120)
    mascara = (((h <= 24) | (h >= 172)) & (s >= s_min) & (v >= v_min)).astype(np.uint8) * 255
    k = max(3, imagen.shape[1] // 128)
    mascara = cv2.morphologyEx(mascara, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE, np.ones((3 * k, 3 * k), np.uint8))
    contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    alto, ancho = imagen.shape[:2]
    contornos = [c for c in contornos if cv2.contourArea(c) >= area_min * alto * ancho]
    if not contornos:
        return (None, None) if con_mascara else None
    mayor = max(contornos, key=cv2.contourArea)
    x, y, w, h_ = cv2.boundingRect(mayor)
    dx, dy = int(w * margen), int(h_ * margen)
    caja = (max(0, x - dx), max(0, y - dy), min(ancho, x + w + dx), min(alto, y + h_ + dy))
    if not con_mascara:
        return caja
    relleno = np.zeros_like(mascara)
    cv2.drawContours(relleno, [mayor], -1, 255, cv2.FILLED)
    return caja, cv2.dilate(relleno, np.ones((5, 5), np.uint8))


def a_yolo(clase: int, x1, y1, x2, y2, ancho: int, alto: int) -> str:
    cx, cy = (x1 + x2) / 2 / ancho, (y1 + y2) / 2 / alto
    return f"{clase} {cx:.6f} {cy:.6f} {(x2 - x1) / ancho:.6f} {(y2 - y1) / alto:.6f}"


# --------------------------------------------------------------------- principal
def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="LaksData -> YOLO (Bfish)")
    p.add_argument("--origen", required=True, help="Carpeta descargada de LaksData (Dataset_Salmon)")
    p.add_argument("--destino", default="datasets/laksdata_yolo")
    p.add_argument("--fraccion-val", type=float, default=0.2)
    p.add_argument("--sin-laboratorio", action="store_true", help="Excluir las 60 fotos del laboratorio NMBU")
    p.add_argument("--vistas-previas", type=int, default=40)
    p.add_argument("--semilla", type=int, default=42)
    args = p.parse_args(argv)

    origen, destino = Path(args.origen), Path(args.destino)
    d435 = buscar_directorio(origen, "Images_from_D435_RGB_camera")
    if d435 is None:
        print("No se encontró la carpeta Images_from_D435_RGB_camera dentro de --origen", file=sys.stderr)
        return 1
    dir_planta = next(
        (d for d in d435.iterdir() if d.is_dir() and d.name.startswith("Collected_in_Ler")), None
    )
    dir_lab = next((d for d in d435.iterdir() if d.is_dir() and "NMBU" in d.name), None)
    dir_manchas = buscar_directorio(origen, "Images_with_spots")
    dir_etiquetas = buscar_directorio(origen, "Training_data")

    etiquetas, split_etiquetado = {}, {}
    if dir_etiquetas:
        for split in ("train", "val"):
            for json_via in (dir_etiquetas / split).glob("*.json"):
                if json_via.name.endswith("_coco.json"):
                    continue  # el COCO del dataset trae categorías sin nombre
                for nombre, regiones in leer_via(json_via).items():
                    etiquetas[nombre] = regiones
                    split_etiquetado[nombre] = split
    con_manchas = {f.name for f in dir_manchas.glob("*.jpg")} if dir_manchas else set()
    # Imágenes con manchas pero sin etiqueta (test de los autores): se excluyen
    # para no enseñar al modelo que una mancha visible es "fondo".
    excluidas = con_manchas - set(etiquetas)

    if destino.exists():
        shutil.rmtree(destino)
    for split in ("train", "val"):
        (destino / "images" / split).mkdir(parents=True)
        (destino / "labels" / split).mkdir(parents=True)

    # ---------- planta Lerøy: cada foto es un filete distinto (captura única por pieza),
    # por lo que el split se hace por imagen. Las fotos con manchas respetan el
    # split train/val de los autores.
    rng = random.Random(args.semilla)
    planta = sorted((f for f in dir_planta.glob("*.jpg") if f.name not in excluidas), key=numero)
    sin_etiqueta = [f for f in planta if f.name not in split_etiquetado]
    rng.shuffle(sin_etiqueta)
    n_val = round(len(sin_etiqueta) * args.fraccion_val)
    split_de = {f.name: ("val" if i < n_val else "train") for i, f in enumerate(sin_etiqueta)}
    split_de.update(split_etiquetado)

    conteo = Counter()
    sin_filete = []
    registros = []  # (ruta_destino, lineas)

    def guardar(f: Path, prefijo: str, split: str, caja, lineas_extra: list[str], ancho: int, alto: int):
        nombre = f"{prefijo}_{f.stem}"
        lineas = []
        if caja is not None:
            lineas.append(a_yolo(0, *caja, ancho, alto))
            conteo[(split, "filete")] += 1
        lineas += lineas_extra
        shutil.copy2(f, destino / "images" / split / f"{nombre}.jpg")
        (destino / "labels" / split / f"{nombre}.txt").write_text(
            "\n".join(lineas) + ("\n" if lineas else "")
        )
        registros.append((destino / "images" / split / f"{nombre}.jpg", lineas))
        conteo[(split, "imagenes")] += 1

    for f in planta:
        img = cv2.imread(str(f))
        alto, ancho = img.shape[:2]
        caja = caja_filete(img, laboratorio=False)
        split = split_de[f.name]
        extra = []
        for clase, puntos in etiquetas.get(f.name, []):
            xs, ys = [pt[0] for pt in puntos], [pt[1] for pt in puntos]
            extra.append(a_yolo(clase, min(xs), min(ys), max(xs), max(ys), ancho, alto))
            conteo[(split, NOMBRES[clase])] += 1
        if caja is None:
            sin_filete.append(f.name)
        guardar(f, "laks", split, caja, extra, ancho, alto)

    # ---------- laboratorio NMBU: solo entrenamiento (otro fondo e iluminación)
    if dir_lab and not args.sin_laboratorio:
        for f in sorted(dir_lab.glob("*.jpg"), key=numero):
            img = cv2.imread(str(f))
            guardar(f, "lakslab", "train", caja_filete(img, laboratorio=True), [], img.shape[1], img.shape[0])

    # ---------- data.yaml (sin "path": Ultralytics usa la carpeta del yaml)
    yaml = [
        "# Generado por preparar_laksdata.py — LaksData convertido a clases Bfish",
        "# Sin split de prueba: el KPI 1 se mide con imágenes propias de Bfish.",
        "train: images/train",
        "val: images/val",
        "names:",
    ]
    yaml += [f"  {i}: {n}" for i, n in enumerate(NOMBRES)]
    (destino / "data.yaml").write_text("\n".join(yaml) + "\n", encoding="utf-8")

    # ---------- vistas previas para revisión manual
    previas = destino / "vista_previa"
    previas.mkdir()
    con_defecto = [r for r in registros if any(not ln.startswith("0 ") for ln in r[1])]
    muestra = con_defecto + rng.sample(registros, min(len(registros), args.vistas_previas))
    for ruta, lineas in muestra[: len(con_defecto) + args.vistas_previas]:
        img = cv2.imread(str(ruta))
        alto, ancho = img.shape[:2]
        for ln in lineas:
            c, cx, cy, w, h = ln.split()
            c, cx, cy, w, h = int(c), float(cx) * ancho, float(cy) * alto, float(w) * ancho, float(h) * alto
            color = COLORES.get(c, (255, 255, 0))
            cv2.rectangle(
                img, (int(cx - w / 2), int(cy - h / 2)), (int(cx + w / 2), int(cy + h / 2)), color, 2
            )
            cv2.putText(img, NOMBRES[c], (int(cx - w / 2), int(cy - h / 2) - 4), 0, 0.5, color, 1)
        cv2.imwrite(str(previas / ruta.name), img)

    # ---------- resumen
    print(f"\nDataset YOLO creado en {destino.resolve()}")
    print(f"Fotos de planta: {len(planta)}  |  excluidas (manchas sin etiqueta): {len(excluidas)}")
    for split in ("train", "val"):
        detalle = ", ".join(f"{n}={conteo[(split, n)]}" for n in ["filete", "hematoma", "descoloracion"])
        print(f"  {split:5s}: {conteo[(split, 'imagenes')]} imágenes ({detalle})")
    if sin_filete:
        print(f"  Aviso: {len(sin_filete)} fotos de planta sin filete detectado (quedan como fondo).")
    print(f"Revise las etiquetas en {previas}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
