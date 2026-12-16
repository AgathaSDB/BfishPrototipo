"""CP-06: detalle de los segundos con CPU del sistema sobre 75 % (monitoreo.csv)."""
import csv, statistics
m = list(csv.DictReader(open("monitoreo.csv", encoding="utf-8"), delimiter=";"))
cpu = [float(r["cpu_sistema_pct"]) for r in m]
sobre = [(float(r["t_s"]), float(r["cpu_sistema_pct"])) for r in m if float(r["cpu_sistema_pct"]) > 75]
lineas = [
    f"Muestras de CPU (1 por segundo): {len(cpu)}",
    f"Promedio {statistics.mean(cpu):.1f} %, mediana {statistics.median(cpu):.1f} %, máximo {max(cpu):.1f} %",
    f"Muestras sobre 75 %: {len(sobre)} ({100 * len(sobre) / len(cpu):.2f} %)",
    "Segundo de la prueba y CPU de cada una: " + ", ".join(f"{t:.0f} s ({c:.1f} %)" for t, c in sobre),
    f"Muestras sobre 75 % entre los segundos 700 y 750: {sum(1 for t, _ in sobre if 700 <= t <= 750)}",
]
open("analisis_cpu.txt", "w", encoding="utf-8").write("\n".join(lineas) + "\n")
print("\n".join(lineas))
