@echo off
rem CP-03 (100 lotes de 100 registros), integridad, pruebas unitarias con cobertura y Ruff.
rem Se lanza como proceso en segundo plano (cp03_completo.py): cerrar esta ventana no lo
rem detiene y el equipo no se suspende mientras corre. Base de prueba bfish_pruebas.
title Bfish - CP-03 lotes
cd /d "%~dp0..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\windows\postgres.ps1"
if errorlevel 1 exit /b 1
if not exist evidencias\CP-03 mkdir evidencias\CP-03
powershell -NoProfile -Command "Start-Process -FilePath '%CD%\.venv\Scripts\python.exe' -ArgumentList 'scripts\pruebas\cp03_completo.py' -WorkingDirectory '%CD%' -WindowStyle Hidden"
echo.
echo CP-03 quedo corriendo en segundo plano (unos 20 a 30 minutos).
echo Avance: evidencias\CP-03\estado_ejecucion.txt
timeout /t 15
