"""Genera las figuras de CP-06 del anexo (latencia y CPU) en evidencias/capturas/."""

import csv
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

E = Path(__file__).resolve().parents[2] / "evidencias"
OUT = E / "capturas"
AZUL, ROJO, GRIS, TEXTO, GRILLA = "#2E5C8A", "#B83B3B", "#7A7A7A", "#222222", "#E3E3E3"
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.edgecolor": "#9A9A9A",
        "axes.labelcolor": TEXTO,
        "xtick.color": TEXTO,
        "ytick.color": TEXTO,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRILLA,
        "grid.linewidth": 0.8,
        "axes.axisbelow": True,
    }
)


def num(v, d=1):
    return f"{v:,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")


entero = FuncFormatter(lambda v, _: num(v, 0))

# CP-06 latencia
lat = [
    float(r["latencia_ms"])
    for r in csv.DictReader(open(E / "CP-06/latencias.csv", encoding="utf-8"), delimiter=";")
]
fig, ax = plt.subplots(figsize=(7.6, 3.6), dpi=200)
ax.hist(lat, bins=range(0, 1050, 10), color=AZUL, edgecolor="white", linewidth=0.3)
linea = ax.axvline(1000, color=GRIS, ls="--", lw=1.2, label="Criterio: menos de 1.000 ms")
s = sorted(lat)
p95 = s[round(0.95 * (len(s) - 1))]
ax.text(
    420,
    ax.get_ylim()[1] * 0.6,
    f"Promedio {num(statistics.mean(lat))} ms\nPercentil 95: {num(p95)} ms\nMáximo {num(max(lat))} ms",
    fontsize=8.5,
    color=TEXTO,
)
ax.set_xlim(0, 1050)
ax.set_xlabel("Latencia lógica por evento (ms)")
ax.set_ylabel("Cantidad de eventos")
ax.xaxis.set_major_formatter(entero)
ax.yaxis.set_major_formatter(entero)
ax.legend(handles=[linea], frameon=False, loc="upper right", fontsize=8.5)
ax.grid(axis="x", visible=False)
fig.tight_layout()
fig.savefig(OUT / "cp06_latencia.png")
plt.close(fig)
print("p95", p95, len(lat))

# CP-06 CPU
m = list(csv.DictReader(open(E / "CP-06/monitoreo.csv", encoding="utf-8"), delimiter=";"))
t = [float(r["t_s"]) / 60 for r in m]
cpu = [float(r["cpu_sistema_pct"]) for r in m]
fig, ax = plt.subplots(figsize=(7.6, 3.4), dpi=200)
ax.plot(t, cpu, color=AZUL, lw=0.8, label="CPU del sistema (1 muestra por segundo)")
sob = [(x, y) for x, y in zip(t, cpu, strict=True) if y > 75]
ax.scatter(
    [x for x, _ in sob],
    [y for _, y in sob],
    s=10,
    color=ROJO,
    zorder=3,
    label=f"Sobre 75 % ({len(sob)} muestras)",
)
ax.axhline(75, color=GRIS, ls="--", lw=1.2, label="Criterio: 75 % o menos")
ax.set_ylim(0, 100)
ax.set_xlim(0, 30.5)
ax.set_xlabel("Minuto de la prueba")
ax.set_ylabel("CPU (%)")
ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.16), ncol=3, fontsize=8)
fig.tight_layout()
fig.savefig(OUT / "cp06_cpu.png")
plt.close(fig)
