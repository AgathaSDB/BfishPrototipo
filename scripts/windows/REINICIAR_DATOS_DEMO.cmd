@echo off
rem Deja la demo como recien instalada: borra turnos, fotos de evidencia y bitacoras de prueba,
rem y vuelve a crear los usuarios demo y 20 turnos de historial para los reportes.
rem La base de datos es PostgreSQL 16 en Docker (contenedor bfish-postgres).
title Bfish - Reiniciar datos de la demo
cd /d "%~dp0..\.."
echo Se borraran TODOS los turnos, filetes, fotos de evidencia y bitacoras de la demo
echo (base de datos PostgreSQL de la demo, contenedor bfish-postgres).
choice /c SN /m "Desea continuar"
if errorlevel 2 exit /b 1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0postgres.ps1" -Reiniciar
if errorlevel 1 (
  echo No se pudo preparar PostgreSQL. Revise que Docker Desktop este abierto.
  pause
  exit /b 1
)
if exist "backend\media" rmdir /s /q "backend\media"
del /q "backend\logs\*" 2>nul
del /q "vision\logs\telemetria.csv" 2>nul
set DB_ENGINE=postgres
set POSTGRES_HOST=127.0.0.1
set PYTHONUTF8=1
cd backend
"..\.venv\Scripts\python.exe" manage.py migrate --noinput
"..\.venv\Scripts\python.exe" manage.py crear_usuarios_demo
"..\.venv\Scripts\python.exe" manage.py poblar_demo --turnos 20
echo.
echo Datos de la demo reiniciados en PostgreSQL. Usuarios: operario, supervisor y admin.
timeout /t 10
