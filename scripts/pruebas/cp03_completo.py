"""Ejecuta CP-03 (100 lotes), integridad, pruebas unitarias con cobertura y Ruff.

Corre como proceso independiente (sin ventana), para que cerrar una ventana no
lo interrumpa, y pide a Windows que no suspenda el equipo mientras dura
(SetThreadExecutionState, solo durante la prueba; no cambia la configuración de
energía). El avance queda en evidencias/CP-03/estado_ejecucion.txt.

Base de datos: bfish_pruebas en el contenedor bfish-postgres.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EV = RAIZ / "evidencias"
ESTADO = EV / "CP-03" / "estado_ejecucion.txt"

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def anotar(texto: str) -> None:
    with ESTADO.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%d-%m-%Y %H:%M:%S} {texto}\n")


def correr(nombre: str, args: list[str], cwd: Path, salida: Path, env: dict) -> int:
    anotar(f"INICIO {nombre}")
    with salida.open("w", encoding="utf-8") as f:
        codigo = subprocess.run(
            args, cwd=cwd, env=env, stdout=f, stderr=subprocess.STDOUT, check=False
        ).returncode
        f.write(f"\nCODIGO_SALIDA={codigo}\n")
    anotar(f"FIN {nombre} codigo={codigo}")
    return codigo


def main() -> int:
    for d in ("CP-02", "CP-03"):
        (EV / d).mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    env = dict(
        os.environ,
        PYTHONUTF8="1",
        DB_ENGINE="postgres",
        POSTGRES_HOST="127.0.0.1",
        POSTGRES_DB="bfish_pruebas",
        DJANGO_DEBUG="true",
    )
    py = sys.executable
    backend = RAIZ / "backend"
    anotar(f"Proceso {os.getpid()} iniciado")
    try:
        correr(
            "CP-03 100 lotes",
            [py, "manage.py", "prueba_cp03", "--salida", str(EV / "CP-03"), "--lotes", "100"],
            backend,
            EV / "CP-03" / "salida_terminal_lotes.txt",
            env,
        )
        correr(
            "Integridad referencial",
            [py, "manage.py", "prueba_integridad", "--salida", str(EV / "CP-03")],
            backend,
            EV / "CP-03" / "salida_integridad.txt",
            env,
        )
        correr(
            "Pruebas unitarias con cobertura",
            [py, "-m", "pytest", "--cov", "--cov-report=term-missing", "-q", "-p", "no:cacheprovider"],
            backend,
            EV / "CP-02" / "pytest_cobertura.txt",
            env,
        )
        ruff = Path(py).with_name("ruff.exe" if os.name == "nt" else "ruff")
        correr("Ruff PEP 8", [str(ruff), "check", "."], RAIZ, EV / "CP-02" / "ruff_pep8.txt", env)
    finally:
        if os.name == "nt":
            ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
        anotar("TERMINADO")
    return 0


if __name__ == "__main__":
    sys.exit(main())
