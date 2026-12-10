@echo off
rem Pruebas unitarias con cobertura (SQLite y PostgreSQL 16) y Ruff, en segundo plano.
title Bfish - Pruebas unitarias
cd /d "%~dp0..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\windows\postgres.ps1"
if errorlevel 1 exit /b 1
powershell -NoProfile -Command "Start-Process -FilePath '%CD%\.venv\Scripts\python.exe' -ArgumentList 'scripts\pruebas\pruebas_unitarias.py' -WorkingDirectory '%CD%' -WindowStyle Hidden"
echo Pruebas unitarias corriendo en segundo plano (unos 12 minutos).
echo Avance: evidencias\CP-02\estado_unitarias.txt
timeout /t 15
