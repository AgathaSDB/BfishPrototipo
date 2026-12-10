@echo off
rem Ejecuta en orden CP-02, CP-03, CP-04 y CP-05 sin pedir nada (cada uno deja su evidencia).
title Bfish - Pruebas CP-02 a CP-05
cd /d "%~dp0..\.."
echo Inicio: %DATE% %TIME% > evidencias\ejecucion_cp02_cp05.txt
call "%~dp0CP02_CP03.cmd"
echo CP-02/CP-03 terminados: %DATE% %TIME% >> evidencias\ejecucion_cp02_cp05.txt
set PYTHONUTF8=1
if not exist evidencias\CP-04 mkdir evidencias\CP-04
".venv\Scripts\python.exe" scripts\pruebas\cp04_yolo.py > evidencias\CP-04\salida_terminal.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> evidencias\CP-04\salida_terminal.txt
echo CP-04 terminado: %DATE% %TIME% >> evidencias\ejecucion_cp02_cp05.txt
if not exist evidencias\CP-05 mkdir evidencias\CP-05
".venv\Scripts\python.exe" scripts\pruebas\cp05_bytetrack.py > evidencias\CP-05\salida_terminal.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> evidencias\CP-05\salida_terminal.txt
echo CP-05 terminado: %DATE% %TIME% >> evidencias\ejecucion_cp02_cp05.txt
echo FIN >> evidencias\ejecucion_cp02_cp05.txt
echo Todas las pruebas terminaron. Evidencia en la carpeta evidencias.
timeout /t 60
