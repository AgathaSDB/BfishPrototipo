@echo off
rem CP-05: video simulado a 9 fps y conteo con ByteTrack. Resultados en evidencias\CP-05
title Bfish - CP-05 seguimiento ByteTrack
cd /d "%~dp0..\.."
set PYTHONUTF8=1
if not exist evidencias\CP-05 mkdir evidencias\CP-05
".venv\Scripts\python.exe" scripts\pruebas\cp05_bytetrack.py > evidencias\CP-05\salida_terminal.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> evidencias\CP-05\salida_terminal.txt
type evidencias\CP-05\salida_terminal.txt
timeout /t 15
