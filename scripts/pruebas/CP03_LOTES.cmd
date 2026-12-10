@echo off
rem CP-03 (100 lotes de 100 registros), integridad referencial, pruebas unitarias con
rem cobertura y Ruff. Base de prueba bfish_pruebas. Dura unos 45 minutos.
title Bfish - CP-03 lotes (NO CERRAR ESTA VENTANA)
cd /d "%~dp0..\.."
set PYTHONUTF8=1
set DB_ENGINE=postgres
set POSTGRES_HOST=127.0.0.1
set POSTGRES_DB=bfish_pruebas
set DJANGO_DEBUG=true
set PY="%CD%\.venv\Scripts\python.exe"
echo ============================================================
echo  Prueba en curso: NO CIERRE ESTA VENTANA (unos 45 minutos)
echo ============================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\windows\postgres.ps1"
if errorlevel 1 exit /b 1
for %%D in (CP-02 CP-03) do if not exist evidencias\%%D mkdir evidencias\%%D
cd backend
echo Inicio: %DATE% %TIME% > ..\evidencias\CP-03\ejecucion_lotes.txt
echo [1/4] CP-03 100 lotes de 100 registros
%PY% manage.py prueba_cp03 --salida ..\evidencias\CP-03 --lotes 100 > ..\evidencias\CP-03\salida_terminal_lotes.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> ..\evidencias\CP-03\salida_terminal_lotes.txt
echo Lotes terminados: %DATE% %TIME% >> ..\evidencias\CP-03\ejecucion_lotes.txt
echo [2/4] Integridad referencial
%PY% manage.py prueba_integridad --salida ..\evidencias\CP-03 > ..\evidencias\CP-03\salida_integridad.txt 2>&1
echo [3/4] Pruebas unitarias con cobertura
%PY% -m pytest --cov --cov-report=term-missing -q -p no:cacheprovider > ..\evidencias\CP-02\pytest_cobertura.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> ..\evidencias\CP-02\pytest_cobertura.txt
cd ..
echo [4/4] Ruff (PEP 8)
".venv\Scripts\ruff.exe" check . > evidencias\CP-02\ruff_pep8.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> evidencias\CP-02\ruff_pep8.txt
echo Fin: %DATE% %TIME% >> evidencias\CP-03\ejecucion_lotes.txt
echo Listo. Ya puede cerrar esta ventana.
timeout /t 600
