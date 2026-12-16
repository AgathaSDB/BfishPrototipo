@echo off
rem Muestra que camaras ve Windows y que indice usa cada una en el motor de vision.
rem Cierre antes la demo (DETENER_DEMO.cmd): una camara en uso puede no responder.
title Bfish - Listar camaras
cd /d "%~dp0..\.."
set PYTHONUTF8=1
".venv\Scripts\python.exe" scripts\windows\listar_camaras.py
echo.
echo Resultado guardado en vision\logs\camaras\camaras.txt
pause
