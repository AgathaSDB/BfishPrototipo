@echo off
rem Paso 0: registra el entorno de prueba (solo lectura).
cd /d "%~dp0..\.."
if not exist evidencias\entorno mkdir evidencias\entorno
set OUT=evidencias\entorno\entorno.txt
echo Fecha: %DATE% %TIME% > %OUT%
echo ==== Sistema operativo >> %OUT%
powershell -NoProfile -Command "Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,OSArchitecture | Format-List; Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | Format-List; \"RAM_GB: \" + [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB,1)" >> %OUT% 2>&1
echo ==== GPU (nvidia-smi) >> %OUT%
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv >> %OUT% 2>&1
echo ==== Docker >> %OUT%
docker version --format "Cliente {{.Client.Version}} / Servidor {{.Server.Version}}" >> %OUT% 2>&1
docker compose version >> %OUT% 2>&1
docker ps -a --format "{{.Names}} {{.Status}}" >> %OUT% 2>&1
echo ==== Python y paquetes >> %OUT%
".venv\Scripts\python.exe" --version >> %OUT% 2>&1
".venv\Scripts\python.exe" -c "import django, rest_framework, channels, cv2, ultralytics, torch; print(\"Django\", django.get_version()); print(\"DRF\", rest_framework.VERSION); print(\"Channels\", channels.__version__); print(\"OpenCV\", cv2.__version__); print(\"Ultralytics\", ultralytics.__version__); print(\"PyTorch\", torch.__version__, \"CUDA\", torch.version.cuda, \"GPU disponible\", torch.cuda.is_available())" >> %OUT% 2>&1
".venv\Scripts\python.exe" -m pip show coverage ruff flake8 locust >> %OUT% 2>&1
echo ==== PostgreSQL (contenedor bfish-postgres) >> %OUT%
docker exec bfish-postgres psql -U bfish -d bfish -tAc "SELECT version()" >> %OUT% 2>&1
docker inspect -f "imagen={{.Config.Image}} salud={{.State.Health.Status}} reinicio={{.HostConfig.RestartPolicy.Name}}" bfish-postgres >> %OUT% 2>&1
echo ==== Git >> %OUT%
git log --oneline -1 >> %OUT% 2>&1
echo Listo: %OUT%
timeout /t 20
