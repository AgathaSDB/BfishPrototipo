@echo off
rem CP-06: estres (video a 9 fps, 5 sesiones, reportes) en la base bfish_pruebas.
rem Requiere haber ejecutado CP-05 (usa evidencias\CP-05\sim.mp4). Dura unos 12 minutos (30 min con CP06_ESTRES_30MIN.cmd).
title Bfish - CP-06 estres
cd /d "%~dp0..\.."
set PYTHONUTF8=1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\windows\postgres.ps1"
if errorlevel 1 exit /b 1
if not exist evidencias\CP-06 mkdir evidencias\CP-06
".venv\Scripts\python.exe" scripts\pruebas\cp06_estres.py %* > evidencias\CP-06\salida_terminal.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> evidencias\CP-06\salida_terminal.txt
type evidencias\CP-06\salida_terminal.txt
timeout /t 60
