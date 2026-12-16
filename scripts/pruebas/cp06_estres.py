"""CP-06: estrés y rendimiento (adaptado: HTTP y WebSocket sin cifrar, sin Nginx).

Informe: inyección sostenida de video simulado a 9 fps con 5 sesiones simultáneas
consultando el Dashboard y exportando reportes PDF/CSV. Criterios: VRAM ≤ 80 %,
CPU ≤ 75 %, pérdida de fotogramas < 0,5 %, latencia lógica < 1,0 s y descarga de
reportes < 3,0 s.

Qué hace (todo en la base de prueba bfish_pruebas):
1. Prepara usuarios de sesión y abre el turno CP06-ESTRES (comando preparar_cp06).
2. Levanta el backend Django y el motor de visión con YOLOv8 en GPU sobre el video
   simulado a 9 fps de CP-05 (evidencias/CP-05/sim.mp4), en modo de decisión por
   cruce de línea, con telemetría por segundo.
3. Abre 5 sesiones (2 supervisores y 3 operarios): cada una inicia sesión, carga
   el Dashboard, mantiene el WebSocket de alertas y consume el video MJPEG. Los
   supervisores descargan el reporte PDF y el CSV cada --reportes-cada-s.
4. Mide cada segundo el uso de CPU del sistema y de memoria y uso de la GPU.

Definiciones de medida:
* Latencia lógica: hora de llegada del evento por WebSocket a la sesión menos la
  hora de captura del fotograma (ts_captura_ms), en el mismo reloj del equipo.
* Pérdida de fotogramas: 1 − fotogramas procesados / fotogramas que entrega el
  video a 9 fps en el mismo intervalo (según la telemetría del motor).
* VRAM: memoria usada de la GPU completa / memoria total (incluye otras apps).

Salida en evidencias/CP-06: resumen.json, latencias.csv, monitoreo.csv,
reportes.csv, sesiones.csv, telemetria_motor.csv y registros del backend y motor.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import requests

RAIZ = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:8000"
CLAVE = "PruebaCP06#2026"
SESIONES = ["cp06_sup1", "cp06_sup2", "cp06_op1", "cp06_op2", "cp06_op3"]
SUPERVISORES = {"cp06_sup1", "cp06_sup2"}


def percentil(valores, p):
    orden = sorted(valores)
    return orden[min(len(orden) - 1, round(p / 100 * (len(orden) - 1)))] if orden else None


def esperar(condicion, segundos):
    limite = time.time() + segundos
    while time.time() < limite:
        try:
            if condicion():
                return True
        except Exception:  # noqa: BLE001, S110 - el servicio aún no responde
            pass
        time.sleep(0.5)
    return False


def http_ok(url):
    return requests.get(url, timeout=2).status_code == 200


def iniciar_sesion(usuario):
    s = requests.Session()
    s.get(f"{BASE}/login/", timeout=10)
    r = s.post(
        f"{BASE}/login/",
        data={"username": usuario, "password": CLAVE, "csrfmiddlewaretoken": s.cookies.get("csrftoken", "")},
        headers={"Referer": f"{BASE}/login/"},
        timeout=10,
        allow_redirects=False,
    )
    if r.status_code != 302 or "sessionid" not in s.cookies:
        raise RuntimeError(f"No se pudo iniciar sesión con {usuario}: HTTP {r.status_code}")
    return s


class Medidor:
    """Acumula las mediciones de todas las sesiones (hilos y bucle asyncio)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.latencias = []  # (sesion, evento, id_filete, ms)
        self.reportes = []  # (sesion, formato, http, segundos, bytes)
        self.monitoreo = []  # (t, cpu_pct, vram_mb, vram_total_mb, gpu_util)
        self.video = {}  # sesion -> [bytes, cuadros]
        self.ws_estado = {}  # sesion -> texto
        self.errores = []

    def agregar(self, lista, fila):
        with self.lock:
            getattr(self, lista).append(fila)


def hilo_monitoreo(med, parar):
    import pynvml

    pynvml.nvmlInit()
    gpu = pynvml.nvmlDeviceGetHandleByIndex(0)
    psutil.cpu_percent(None)
    t0 = time.time()
    while not parar.is_set():
        time.sleep(1.0)
        mem = pynvml.nvmlDeviceGetMemoryInfo(gpu)
        util = pynvml.nvmlDeviceGetUtilizationRates(gpu)
        med.agregar(
            "monitoreo",
            (
                round(time.time() - t0, 1),
                psutil.cpu_percent(None),
                round(mem.used / 1048576, 1),
                round(mem.total / 1048576, 1),
                util.gpu,
            ),
        )
    pynvml.nvmlShutdown()


def hilo_video(med, sesion, parar):
    """Consume el MJPEG como lo haría el navegador y cuenta los cuadros recibidos."""
    med.video[sesion] = [0, 0]
    try:
        with requests.get("http://127.0.0.1:8001/stream.mjpg", stream=True, timeout=10) as r:
            for trozo in r.iter_content(chunk_size=65536):
                if parar.is_set():
                    break
                med.video[sesion][0] += len(trozo)
                med.video[sesion][1] += trozo.count(b"\xff\xd8")
    except Exception as exc:  # noqa: BLE001
        med.agregar("errores", f"video {sesion}: {exc}")


def hilo_reportes(med, sesion, http, cada_s, desfase_s, parar):
    if parar.wait(desfase_s):
        return
    while not parar.is_set():
        for formato in ("pdf", "csv"):
            t = time.perf_counter()
            try:
                r = http.get(f"{BASE}/reportes/", params={"formato": formato}, timeout=60)
                med.agregar(
                    "reportes",
                    (sesion, formato, r.status_code, round(time.perf_counter() - t, 3), len(r.content)),
                )
            except Exception as exc:  # noqa: BLE001
                med.agregar("errores", f"reporte {sesion} {formato}: {exc}")
        if parar.wait(cada_s):
            return


def bucle_websocket(med, cookies, parar):
    from autobahn.asyncio.websocket import WebSocketClientFactory, WebSocketClientProtocol

    class Cliente(WebSocketClientProtocol):
        sesion = ""

        def onOpen(self):  # noqa: N802
            med.ws_estado[self.sesion] = "abierto"

        def onMessage(self, payload, is_binary):  # noqa: N802
            llegada = time.time() * 1000
            try:
                ev = json.loads(payload.decode("utf-8"))
            except ValueError:
                return
            if ev.get("evento") in ("filete", "defecto") and ev.get("ts_captura_ms"):
                med.agregar(
                    "latencias",
                    (
                        self.sesion,
                        ev["evento"],
                        ev.get("id_filete", ""),
                        round(llegada - float(ev["ts_captura_ms"]), 1),
                    ),
                )

        def onClose(self, was_clean, code, reason):  # noqa: N802
            med.ws_estado[self.sesion] = f"cerrado {code}"

    async def principal():
        loop = asyncio.get_running_loop()
        transportes = []
        for sesion, sid in cookies.items():
            fabrica = WebSocketClientFactory(
                "ws://127.0.0.1:8000/ws/linea/", origin=BASE, headers={"Cookie": f"sessionid={sid}"}
            )

            def crear(sesion=sesion):
                p = Cliente()
                p.sesion = sesion
                return p

            fabrica.protocol = crear
            transporte, _ = await loop.create_connection(fabrica, "127.0.0.1", 8000)
            transportes.append(transporte)
        while not parar.is_set():
            await asyncio.sleep(0.5)
        for t in transportes:
            t.close()

    asyncio.run(principal())


def proceso(args, cwd, log, env):
    return subprocess.Popen(
        args,
        cwd=cwd,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--duracion-min", type=float, default=10.0)
    p.add_argument("--video", default=str(RAIZ / "evidencias" / "CP-05" / "sim.mp4"))
    p.add_argument("--pesos", default=str(RAIZ / "vision" / "modelos" / "best.pt"))
    p.add_argument("--salida", default=str(RAIZ / "evidencias" / "CP-06"))
    p.add_argument("--reportes-cada-s", type=float, default=120.0)
    a = p.parse_args()

    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    if not Path(a.video).exists():
        print(f"No existe el video {a.video}: ejecute primero CP-05.")
        return 1
    py = sys.executable
    env = dict(
        os.environ,
        DB_ENGINE="postgres",
        POSTGRES_HOST="127.0.0.1",
        POSTGRES_DB="bfish_pruebas",
        DJANGO_DEBUG="true",
        DJANGO_ALLOWED_HOSTS="localhost,127.0.0.1",
        PYTHONUTF8="1",
        STREAM_URL="http://127.0.0.1:8001/stream.mjpg",
    )
    backend = RAIZ / "backend"
    preparacion = subprocess.run(
        [py, "manage.py", "preparar_cp06"], cwd=backend, env=env, capture_output=True, text=True, check=False
    )
    (salida / "preparacion.txt").write_text(preparacion.stdout + preparacion.stderr, encoding="utf-8")
    if preparacion.returncode != 0:
        print(preparacion.stdout, preparacion.stderr)
        return 1
    id_turno = json.loads(preparacion.stdout.strip().splitlines()[-1])["id_turno"]

    telemetria = salida / "telemetria_motor.csv"
    telemetria.unlink(missing_ok=True)
    log_backend = (salida / "backend.log").open("w", encoding="utf-8")
    log_motor = (salida / "motor.log").open("w", encoding="utf-8")
    p_backend = proceso([py, "manage.py", "runserver", "8000", "--noreload"], backend, log_backend, env)
    p_motor = None
    med = Medidor()
    parar = threading.Event()
    hilos = []
    try:
        if not esperar(lambda: http_ok(f"{BASE}/api/salud/"), 90):
            raise RuntimeError("El backend no respondió /api/salud/")
        p_motor = proceso(
            [
                py, "-m", "bfish_vision",
                "--fuente", str(Path(a.video).resolve()),
                "--detector", "yolo", "--pesos", str(Path(a.pesos).resolve()),
                "--transporte", "http", "--decision", "linea",
                "--telemetria", str(telemetria.resolve()),
            ],
            RAIZ / "vision", log_motor, env,
        )  # fmt: skip
        if not esperar(lambda: http_ok("http://127.0.0.1:8001/salud"), 120):
            raise RuntimeError("El motor de visión no respondió /salud")
        time.sleep(10)  # calentamiento de la GPU

        sesiones = {}
        carga_dashboard = {}
        for usuario in SESIONES:
            s = iniciar_sesion(usuario)
            t = time.perf_counter()
            r = s.get(f"{BASE}/", timeout=10)
            carga_dashboard[usuario] = (r.status_code, round(time.perf_counter() - t, 3))
            sesiones[usuario] = s

        inicio = time.time()
        hilos.append(threading.Thread(target=hilo_monitoreo, args=(med, parar), daemon=True))
        cookies = {u: s.cookies["sessionid"] for u, s in sesiones.items()}
        hilos.append(threading.Thread(target=bucle_websocket, args=(med, cookies, parar), daemon=True))
        for u in SESIONES:
            hilos.append(threading.Thread(target=hilo_video, args=(med, u, parar), daemon=True))
        for i, u in enumerate(sorted(SUPERVISORES)):
            hilos.append(
                threading.Thread(
                    target=hilo_reportes,
                    args=(med, u, sesiones[u], a.reportes_cada_s, 30 + i * a.reportes_cada_s / 2, parar),
                    daemon=True,
                )
            )
        for h in hilos:
            h.start()
        print(f"CP-06 en curso durante {a.duracion_min} min (turno {id_turno})...")
        while time.time() - inicio < a.duracion_min * 60:
            time.sleep(5)
            if p_motor.poll() is not None or p_backend.poll() is not None:
                med.agregar("errores", "un proceso terminó antes de tiempo")
                break
        duracion = time.time() - inicio
    finally:
        parar.set()
        for h in hilos:
            h.join(timeout=15)
        for proc in (p_motor, p_backend):
            if proc and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
        log_backend.close()
        log_motor.close()

    # ------------------------------------------------------------- archivos de detalle
    def escribir(nombre, encabezado, filas):
        with (salida / nombre).open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(encabezado)
            w.writerows(filas)

    escribir("latencias.csv", ["sesion", "evento", "id_filete", "latencia_ms"], med.latencias)
    escribir("reportes.csv", ["sesion", "formato", "http", "segundos", "bytes"], med.reportes)
    escribir(
        "monitoreo.csv",
        ["t_s", "cpu_sistema_pct", "vram_usada_mb", "vram_total_mb", "gpu_util_pct"],
        med.monitoreo,
    )
    escribir(
        "sesiones.csv",
        ["sesion", "carga_dashboard_http", "carga_dashboard_s", "video_bytes", "video_cuadros", "websocket"],
        [
            [u, *carga_dashboard.get(u, ("", "")), *med.video.get(u, ["", ""]), med.ws_estado.get(u, "")]
            for u in SESIONES
        ],
    )

    # ------------------------------------------------------------- pérdida de fotogramas
    filas = []
    if telemetria.exists():
        with telemetria.open(encoding="utf-8") as f:
            filas = list(csv.DictReader(f, delimiter=";"))
    perdida = None
    fps_video = 9.0
    if len(filas) > 2:
        from datetime import datetime

        t_ini = datetime.fromisoformat(filas[0]["timestamp"])
        t_fin = datetime.fromisoformat(filas[-1]["timestamp"])
        intervalo = (t_fin - t_ini).total_seconds()
        procesados = sum(int(f["fotogramas"]) for f in filas[1:])
        esperados = fps_video * intervalo
        perdida = {
            "intervalo_s": intervalo,
            "fotogramas_procesados": procesados,
            "fotogramas_esperados_9fps": round(esperados, 1),
            "perdida_pct": round(max(0.0, 1 - procesados / esperados) * 100, 3) if esperados else None,
            "fallos_lectura": sum(int(f["fallos_lectura"] or 0) for f in filas),
            "fps_promedio": round(statistics.mean(float(f["fps"]) for f in filas[1:]), 2),
            "inferencia_ms_prom": round(
                statistics.mean(float(f["inferencia_ms_prom"]) for f in filas[1:] if f["inferencia_ms_prom"]),
                1,
            ),
            "inferencia_ms_max": max(
                float(f["inferencia_ms_max"]) for f in filas[1:] if f["inferencia_ms_max"]
            ),
            "filetes_emitidos": filas[-1]["filetes"],
            "defectuosos_emitidos": filas[-1]["defectuosos"],
            "descartados_cola": filas[-1]["descartados"],
        }

    lat = [x[3] for x in med.latencias]
    cpu = [m[1] for m in med.monitoreo]
    vram_pct = [m[2] / m[3] * 100 for m in med.monitoreo if m[3]]
    rep = [r[3] for r in med.reportes if r[2] == 200]
    registrados = None
    consulta = (
        "from calidad.models import RegistroFilete as R; "
        f"print(R.objects.filter(id_turno={id_turno}).count())"
    )
    salida_conteo = subprocess.run(
        [py, "manage.py", "shell", "-c", consulta],
        cwd=backend,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    m = re.search(r"(\d+)\s*$", salida_conteo.stdout.strip())
    if m:
        registrados = int(m.group(1))

    resumen = {
        "caso": "CP-06",
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "duracion_s": round(duracion, 1),
        "id_turno": id_turno,
        "sesiones": len(SESIONES),
        "video": str(Path(a.video).name),
        "carga_dashboard": carga_dashboard,
        "latencia_logica_ms": {
            "mediciones": len(lat),
            "promedio": round(statistics.mean(lat), 1) if lat else None,
            "p95": percentil(lat, 95),
            "maximo": max(lat) if lat else None,
            "sobre_1000ms": sum(1 for x in lat if x >= 1000),
        },
        "cpu_sistema_pct": {
            "promedio": round(statistics.mean(cpu), 1) if cpu else None,
            "p95": percentil(cpu, 95),
            "maximo": max(cpu) if cpu else None,
        },
        "vram_pct": {
            "promedio": round(statistics.mean(vram_pct), 1) if vram_pct else None,
            "maximo": round(max(vram_pct), 1) if vram_pct else None,
            "total_mb": med.monitoreo[0][3] if med.monitoreo else None,
        },
        "gpu_util_pct_promedio": round(statistics.mean(m[4] for m in med.monitoreo), 1)
        if med.monitoreo
        else None,
        "fotogramas": perdida,
        "reportes": {
            "descargas": len(med.reportes),
            "http_200": len(rep),
            "segundos_promedio": round(statistics.mean(rep), 3) if rep else None,
            "segundos_maximo": max(rep) if rep else None,
            "sobre_3s": sum(1 for x in rep if x >= 3.0),
        },
        "filetes_registrados_en_bd": registrados,
        "errores": med.errores,
    }
    (salida / "resumen.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resumen, indent=2, ensure_ascii=False))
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
