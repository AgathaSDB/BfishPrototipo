@echo off
rem CP-02 (RBAC), CP-03 (descarte y alerta de merma) e integridad referencial.
rem Usan la base de prueba bfish_pruebas (no la de la demo) en el contenedor bfish-postgres.
rem Tambien corre las pruebas unitarias con cobertura y el analisis PEP 8 (Ruff).
title Bfish - CP-02 y CP-03
cd /d "%~dp0..\.."
set PYTHONUTF8=1
set DB_ENGINE=postgres
set POSTGRES_HOST=127.0.0.1
set POSTGRES_DB=bfish_pruebas
set DJANGO_DEBUG=true
set PY="%CD%\.venv\Scripts\python.exe"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\windows\postgres.ps1"
if errorlevel 1 exit /b 1
docker exec bfish-postgres psql -U bfish -d bfish -tAc "SELECT 1 FROM pg_database WHERE datname='bfish_pruebas'" | find "1" >nul || docker exec bfish-postgres createdb -U bfish bfish_pruebas
for %%D in (CP-02 CP-03) do if not exist evidencias\%%D mkdir evidencias\%%D
cd backend
echo [1/6] Migraciones en bfish_pruebas
%PY% manage.py migrate --noinput > ..\evidencias\CP-02\migraciones.txt 2>&1
echo [2/6] CP-02 RBAC
%PY% manage.py prueba_cp02 --salida ..\evidencias\CP-02 > ..\evidencias\CP-02\salida_terminal.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> ..\evidencias\CP-02\salida_terminal.txt
echo [3/6] CP-03 un lote de 100 registros
%PY% manage.py prueba_cp03 --salida ..\evidencias\CP-03 > ..\evidencias\CP-03\salida_terminal.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> ..\evidencias\CP-03\salida_terminal.txt
echo [4/6] CP-03 100 lotes de 100 registros
%PY% manage.py prueba_cp03 --salida ..\evidencias\CP-03 --lotes 100 > ..\evidencias\CP-03\salida_terminal_lotes.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> ..\evidencias\CP-03\salida_terminal_lotes.txt
echo [5/6] Integridad referencial
%PY% manage.py prueba_integridad --salida ..\evidencias\CP-03 > ..\evidencias\CP-03\salida_integridad.txt 2>&1
echo [6/6] Pruebas unitarias con cobertura y Ruff (PEP 8)
%PY% -m pytest --cov --cov-report=term-missing -q -p no:cacheprovider > ..\evidencias\CP-02\pytest_cobertura.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> ..\evidencias\CP-02\pytest_cobertura.txt
cd ..
".venv\Scripts\ruff.exe" check . > evidencias\CP-02\ruff_pep8.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> evidencias\CP-02\ruff_pep8.txt
echo Listo: evidencias\CP-02 y evidencias\CP-03
