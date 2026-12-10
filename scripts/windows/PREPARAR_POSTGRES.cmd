@echo off
rem Prepara PostgreSQL 16 en Docker para la demo, sin borrar datos:
rem levanta el contenedor bfish-postgres, crea las tablas del Anexo 8 y,
rem si la base esta vacia, los usuarios demo y 20 turnos de historial.
title Bfish - Preparar PostgreSQL
cd /d "%~dp0..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0postgres.ps1"
if errorlevel 1 (
  echo No se pudo preparar PostgreSQL. Revise que Docker Desktop este abierto.
  timeout /t 60
  exit /b 1
)
set DB_ENGINE=postgres
set POSTGRES_HOST=127.0.0.1
set PYTHONUTF8=1
cd backend
if not exist logs mkdir logs
"..\.venv\Scripts\python.exe" manage.py migrate --noinput
"..\.venv\Scripts\python.exe" manage.py preparar_demo > "logs\preparar_postgres.txt" 2>&1
type "logs\preparar_postgres.txt"
echo.
echo Listo. La demo usa ahora PostgreSQL 16 (contenedor bfish-postgres).
timeout /t 60
