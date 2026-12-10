@echo off
rem Servidor del prototipo sobre la base de prueba bfish_pruebas (sin motor de vision),
rem para revisar y capturar las pantallas de las pruebas CP-02 y CP-03.
title Bfish - Servidor de la base de prueba
cd /d "%~dp0..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\windows\postgres.ps1"
if errorlevel 1 exit /b 1
set PYTHONUTF8=1
set DB_ENGINE=postgres
set POSTGRES_HOST=127.0.0.1
set POSTGRES_DB=bfish_pruebas
set DJANGO_DEBUG=true
cd backend
echo Servidor de PRUEBA (base bfish_pruebas) en http://localhost:8000
"..\.venv\Scripts\python.exe" manage.py runserver 8000
