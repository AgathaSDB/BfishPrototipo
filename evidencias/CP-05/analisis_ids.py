"""Análisis de CP-05: verifica que cada cruce corresponda a una pieza distinta y
caracteriza los identificadores que no cruzan la línea. Entrada: conteo.csv, pistas.csv
y video.json de esta carpeta. Salida: analisis_ids.txt."""
import collections, csv, json, statistics
v = json.load(open("video.json", encoding="utf-8"))
ancho = int(v["resolucion"].split("x")[0])
px_m = ancho / v["ancho_visible_m"]
vel = v["velocidad_cinta_m_s"] * px_m / v["fps"]
largo = int(v["largo_pieza_m"] * px_m)
paso = largo + v["separacion_entre_piezas_m"] * px_m
cruces = list(csv.DictReader(open("conteo.csv", encoding="utf-8"), delimiter=";"))
pistas = list(csv.DictReader(open("pistas.csv", encoding="utf-8"), delimiter=";"))
pieza = []
for c in cruces:
    f, cx = int(c["fotograma_cruce"]), float(c["centro_x"])
    pieza.append(min(range(v["piezas_reales"]), key=lambda i: abs(-largo - i * paso + largo / 2 + f * vel - cx)))
n = collections.Counter(pieza)
contados = {int(c["track_id"]) for c in cruces}
por_id = collections.defaultdict(list)
for p in pistas:
    por_id[int(p["track_id"])].append((float(p["centro_x"]), float(p["ancho_caja"])))
extra = [t for t in por_id if t not in contados]
lado = collections.Counter("izquierda" if max(x for x, _ in por_id[t]) < ancho / 2 else "derecha" for t in extra)
lineas = [
    f"Cruces registrados: {len(cruces)}",
    f"Piezas distintas a las que corresponden: {len(n)} de {v['piezas_reales']}",
    f"Piezas contadas más de una vez: {sum(1 for k in n.values() if k > 1)}",
    f"Piezas sin contar: {v['piezas_reales'] - len(n)}",
    f"Identificadores distintos vistos: {len(por_id)} ({len(contados)} contados, {len(extra)} sin cruce)",
    f"Identificadores sin cruce antes de la línea (lado izquierdo): {lado['izquierda']}; después: {lado['derecha']}",
    f"Detecciones por identificador sin cruce: mín {min(len(por_id[t]) for t in extra)}, máx {max(len(por_id[t]) for t in extra)}, mediana {statistics.median(len(por_id[t]) for t in extra)}",
    f"Centro x de esas detecciones: mediana {statistics.median(x for t in extra for x, _ in por_id[t]):.1f} px",
    f"Ancho de caja: mediana {statistics.median(a for t in extra for _, a in por_id[t]):.1f} px sin cruce; {statistics.median(a for t in contados for _, a in por_id[t]):.1f} px contados",
]
open("analisis_ids.txt", "w", encoding="utf-8").write("\n".join(lineas) + "\n")
print("\n".join(lineas))
