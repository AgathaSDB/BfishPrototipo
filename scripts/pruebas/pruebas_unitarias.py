"""Pruebas unitarias con cobertura en SQLite (por defecto) y en PostgreSQL 16, más Ruff.

Proceso independiente (sin ventana) que evita la suspensión del equipo mientras
corre. Avance en evidencias/CP-02/estado_unitarias.txt.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EV = RAIZ / "evidencias" / "CP-02"
ESTADO = EV / "estado_unitarias.txt"


def anotar(texto: str) -> None:
    with ESTADO.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%d-%m-%Y %H:%M:%S} {texto}\n")


def correr(nombre, args, cwd, salida, env):
    anotar(f"INICIO {nombre}")
    with salida.open("w", encoding="utf-8") as f:
        codigo = subprocess.run(
            args, cwd=cwd, env=env, stdout=f, stderr=subprocess.STDOUT, check=False
        ).returncode
        f.write(f"\nCODIGO_SALIDA={codigo}\n")
    anotar(f"FIN {nombre} codigo={codigo}")


def main() -> int:
    EV.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    base = dict(os.environ, PYTHONUTF8="1")
    pytest = [
        sys.executable,
        "-m",
        "pytest",
        "--cov",
        "--cov-report=term-missing",
        "-q",
        "-p",
        "no:cacheprovider",
    ]
    backend = RAIZ / "backend"
    try:
        correr("pytest SQLite", pytest, backend, EV / "pytest_cobertura_sqlite.txt", base)
        postgres = dict(
            base,
            TEST_DB="postgres",
            POSTGRES_HOST="127.0.0.1",
            POSTGRES_DB="bfish_pruebas",
            DB_ENGINE="postgres",
        )
        correr("pytest PostgreSQL", pytest, backend, EV / "pytest_cobertura_postgres.txt", postgres)
        ruff = Path(sys.executable).with_name("ruff.exe" if os.name == "nt" else "ruff")
        correr("Ruff PEP 8", [str(ruff), "check", "."], RAIZ, EV / "ruff_pep8.txt", base)
    finally:
        if os.name == "nt":
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        anotar("TERMINADO")
    return 0


if __name__ == "__main__":
    sys.exit(main())
