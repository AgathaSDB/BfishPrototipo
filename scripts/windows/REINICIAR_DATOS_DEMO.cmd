@echo off
rem Deja la demo como recien instalada: borra turnos, fotos de evidencia y bitacoras de prueba,
rem y vuelve a crear los usuarios demo y 20 turnos de historial para los reportes.
title Bfish - Reiniciar datos de la demo
cd /d "%~dp0..\.."
if exist "backend\db.sqlite3" (
  echo Se borraran TODOS los turnos, filetes, fotos de evidencia y bitacoras de la demo.
  choice /c SN /m "Desea continuar"
  if errorlevel 2 exit /b 1
  del /q "backend\db.sqlite3"
  if exist "backend\media" rmdir /s /q "backend\media"
  del /q "backend\logs\*" 2>nul
  del /q "vision\logs\telemetria.csv" 2>nul
)
set DB_ENGINE=sqlite
set PYTHONUTF8=1
cd backend
"..\.venv\Scripts\python.exe" manage.py migrate --noinput
"..\.venv\Scripts\python.exe" manage.py crear_usuarios_demo
"..\.venv\Scripts\python.exe" manage.py poblar_demo --turnos 20
echo.
echo Datos de la demo reiniciados. Usuarios: operario, supervisor y admin.
timeout /t 10
