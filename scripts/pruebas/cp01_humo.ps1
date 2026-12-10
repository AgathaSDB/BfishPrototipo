<#
  CP-01 Prueba de humo, adaptada al entorno de prueba acordado por el equipo
  (Windows + Docker Desktop, sin Ubuntu Server, sin Nginx y sin HTTPS; ver
  evidencias\ADAPTACION_PRUEBAS.md).

  Criterio: 100 % de servicios saludables en 60 s o menos desde que se inicia Docker
  Desktop, y respuesta HTTP 200 del Dashboard en menos de 200 ms.

  Se detienen la demo, el contenedor de PostgreSQL y Docker Desktop (si Docker tiene
  contenedores de otros proyectos en marcha, Docker Desktop no se cierra y el arranque
  en frio cubre solo los servicios del prototipo); luego se cronometra el arranque:
    1. Docker Desktop responde (docker info)
    2. Contenedor bfish-postgres en estado healthy
    3. Backend Django responde /api/salud/ con HTTP 200 (base de datos conectada)
    4. Motor de vision responde /salud en el puerto 8001 (fuente sintetica)
  Despues mide N solicitudes HTTP a /login/ (pagina del Dashboard) y a /api/salud/.
  No reinicia el computador ni cambia la configuracion de Docker.

  Evidencia en evidencias\CP-01\
#>
param([int]$Solicitudes = 30)

$ErrorActionPreference = "Continue"
$Raiz = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Ev = Join-Path $Raiz "evidencias\CP-01"
New-Item -ItemType Directory -Force -Path $Ev | Out-Null
$sello = Get-Date -Format "yyyyMMdd_HHmmss"
Start-Transcript -Path (Join-Path $Ev "salida_terminal_$sello.txt") | Out-Null

$VPy = Join-Path $Raiz ".venv\Scripts\python.exe"
$Compose = Join-Path $Raiz "docker-compose.bd.yml"
$DockerExe = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"

function Docker-Responde {
    & docker info *> $null
    return ($LASTEXITCODE -eq 0)
}
function Http-Codigo([string]$url, [int]$timeoutMs = 2000) {
    try {
        $req = [System.Net.WebRequest]::Create($url)
        $req.Timeout = $timeoutMs
        $resp = $req.GetResponse()
        $codigo = [int]$resp.StatusCode
        $resp.Close()
        return $codigo
    } catch [System.Net.WebException] {
        if ($_.Exception.Response) { return [int]$_.Exception.Response.StatusCode }
        return 0
    } catch { return 0 }
}
function Esperar([scriptblock]$condicion, [int]$maxSeg) {
    $limite = (Get-Date).AddSeconds($maxSeg)
    while ((Get-Date) -lt $limite) {
        if (& $condicion) { return $true }
        Start-Sleep -Milliseconds 250
    }
    return $false
}

Write-Host "=== CP-01 Prueba de humo: $(Get-Date -Format 'dd-MM-yyyy HH:mm:ss') ==="

# --------------------------------------------------------------- 0. Estado en frio
Write-Host "Deteniendo demo, contenedor y Docker Desktop..."
Get-CimInstance Win32_Process | Where-Object {
    $_.ProcessId -ne $PID -and ($_.CommandLine -like '*bfish_vision*' -or $_.CommandLine -like '*manage.py runserver*')
} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
if (Docker-Responde) { & docker compose -f $Compose stop | Out-Null }

# Si Docker tiene contenedores de otros proyectos en marcha, no se cierra Docker Desktop:
# el arranque en frio cubre solo los servicios del prototipo.
$otros = @()
if (Docker-Responde) {
    $otros = @(& docker ps --format "{{.Names}}" 2>$null | Where-Object { $_ -and $_ -ne "bfish-postgres" })
}
if ($otros.Count -gt 0) {
    $metodoParada = "solo servicios del prototipo (Docker Desktop sigue activo por otros contenedores: " + ($otros -join ", ") + ")"
    $frio = -not ((& docker inspect -f "{{.State.Running}}" bfish-postgres 2>$null) -eq "true")
} else {
    $metodoParada = "docker desktop stop"
    & docker desktop stop *> $null
    if ($LASTEXITCODE -ne 0) {
        $metodoParada = "cierre del proceso Docker Desktop"
        Get-Process "Docker Desktop" -ErrorAction SilentlyContinue | Stop-Process -Force
        & wsl --shutdown *> $null
    }
    $frio = Esperar { -not (Docker-Responde) } 90
}
Write-Host "Servicios detenidos: $frio (metodo: $metodoParada)"
Start-Sleep -Seconds 5

# --------------------------------------------------------------- 1. Arranque cronometrado
$env:DB_ENGINE = "postgres"
$env:POSTGRES_HOST = "127.0.0.1"
$env:DJANGO_DEBUG = "true"
$env:PYTHONUTF8 = "1"
$env:STREAM_URL = "http://localhost:8001/stream.mjpg"

$reloj = [System.Diagnostics.Stopwatch]::StartNew()
$inicio = Get-Date
Write-Host "T0 = $($inicio.ToString('HH:mm:ss.fff')): arranque"

if ($otros.Count -gt 0) {
    $metodoArranque = "Docker Desktop ya activo"
} else {
    $metodoArranque = "docker desktop start"
    & docker desktop start *> $null
    if ($LASTEXITCODE -ne 0) {
        $metodoArranque = "Docker Desktop.exe"
        if (Test-Path $DockerExe) { Start-Process $DockerExe }
    }
}
$okDocker = Esperar { Docker-Responde } 240
$tDocker = $reloj.Elapsed.TotalSeconds
Write-Host ("Docker responde: {0} a los {1:N1} s" -f $okDocker, $tDocker)

& docker compose -f $Compose up -d | Out-Null
$okDb = Esperar { (& docker inspect -f "{{.State.Health.Status}}" bfish-postgres 2>$null) -eq "healthy" } 120
$tDb = $reloj.Elapsed.TotalSeconds
Write-Host ("PostgreSQL healthy: {0} a los {1:N1} s" -f $okDb, $tDb)

$cmdBackend = "`$host.UI.RawUI.WindowTitle='Bfish - Backend Django (CP-01)'; & '$VPy' manage.py runserver 8000"
Start-Process powershell -WorkingDirectory (Join-Path $Raiz "backend") -ArgumentList "-NoExit", "-Command", $cmdBackend -WindowStyle Minimized
$okWeb = Esperar { (Http-Codigo "http://127.0.0.1:8000/api/salud/") -eq 200 } 120
$tWeb = $reloj.Elapsed.TotalSeconds
Write-Host ("Backend /api/salud/ 200: {0} a los {1:N1} s" -f $okWeb, $tWeb)

$cmdVision = "`$host.UI.RawUI.WindowTitle='Bfish - Motor de vision (CP-01)'; " +
             "& '$VPy' -m bfish_vision --fuente sintetica --detector simulado --transporte http"
Start-Process powershell -WorkingDirectory (Join-Path $Raiz "vision") -ArgumentList "-NoExit", "-Command", $cmdVision -WindowStyle Minimized
$okVision = Esperar { (Http-Codigo "http://127.0.0.1:8001/salud") -eq 200 } 120
$tVision = $reloj.Elapsed.TotalSeconds
Write-Host ("Motor de vision /salud 200: {0} a los {1:N1} s" -f $okVision, $tVision)
$reloj.Stop()

# --------------------------------------------------------------- 2. Tiempos de respuesta HTTP
Write-Host "Midiendo $Solicitudes solicitudes a /login/ y /api/salud/..."
$filas = @()
foreach ($ruta in @("/login/", "/api/salud/")) {
    for ($i = 1; $i -le $Solicitudes; $i++) {
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        $codigo = Http-Codigo ("http://127.0.0.1:8000" + $ruta) 5000
        $sw.Stop()
        $filas += [pscustomobject]@{
            ruta = $ruta; solicitud = $i; http = $codigo
            ms = [math]::Round($sw.Elapsed.TotalMilliseconds, 1)
        }
        Start-Sleep -Milliseconds 200
    }
}
$filas | Export-Csv -Path (Join-Path $Ev "respuestas_http.csv") -NoTypeInformation -Delimiter ";" -Encoding UTF8

function Resumen([string]$ruta) {
    $sel = $filas | Where-Object { $_.ruta -eq $ruta }
    $ms = @($sel | ForEach-Object { $_.ms } | Sort-Object)
    $p95 = $ms[[math]::Min($ms.Count - 1, [math]::Round(0.95 * ($ms.Count - 1)))]
    return [ordered]@{
        solicitudes = $ms.Count
        http_200 = @($sel | Where-Object { $_.http -eq 200 }).Count
        ms_promedio = [math]::Round(($ms | Measure-Object -Average).Average, 1)
        ms_p95 = $p95
        ms_max = ($ms | Measure-Object -Maximum).Maximum
        ms_primera = ($sel | Select-Object -First 1).ms
        sobre_200ms = @($ms | Where-Object { $_ -ge 200 }).Count
    }
}

# --------------------------------------------------------------- 3. Estado de contenedores
$inspeccion = & docker inspect -f "imagen={{.Config.Image}} estado={{.State.Status}} salud={{.State.Health.Status}} reinicio={{.HostConfig.RestartPolicy.Name}}" bfish-postgres 2>&1
$versionPg = & docker exec bfish-postgres psql -U bfish -d bfish -tAc "SELECT version()" 2>&1
$versionDocker = & docker version --format "Cliente {{.Client.Version}} / Servidor {{.Server.Version}}" 2>&1
(& docker ps -a --format "{{.Names}} | {{.Image}} | {{.Status}}" 2>&1) | Out-File (Join-Path $Ev "docker_ps.txt") -Encoding utf8

$resumen = [ordered]@{
    caso = "CP-01"
    fecha = (Get-Date -Format "yyyy-MM-ddTHH:mm:ss")
    equipo = $env:COMPUTERNAME
    servicios_detenidos_antes = $frio
    otros_contenedores = ($otros -join ", ")
    metodo_parada = $metodoParada
    metodo_arranque = $metodoArranque
    t0 = $inicio.ToString("HH:mm:ss.fff")
    segundos = [ordered]@{
        docker = [math]::Round($tDocker, 1)
        postgres_healthy = [math]::Round($tDb, 1)
        backend_salud_200 = [math]::Round($tWeb, 1)
        motor_vision_salud_200 = [math]::Round($tVision, 1)
    }
    servicios_ok = [ordered]@{ docker = $okDocker; postgres = $okDb; backend = $okWeb; motor_vision = $okVision }
    servicios_saludables_pct = [math]::Round(100 * (@($okDocker, $okDb, $okWeb, $okVision) | Where-Object { $_ }).Count / 4, 1)
    todos_en_60s = ($okDocker -and $okDb -and $okWeb -and $okVision -and $tVision -le 60)
    http_login = Resumen "/login/"
    http_api_salud = Resumen "/api/salud/"
    contenedor_postgres = "$inspeccion"
    postgres_version = "$versionPg".Trim()
    docker_version = "$versionDocker"
    entorno = "Windows + Docker Desktop (PostgreSQL 16), Django y motor de vision por HTTP"
    criterio = "100 % de servicios saludables en <= 60 s y HTTP 200 del Dashboard en < 200 ms"
}
$resumen | ConvertTo-Json -Depth 5 | Out-File (Join-Path $Ev "resumen_$sello.json") -Encoding utf8
$resumen | ConvertTo-Json -Depth 5 | Write-Host

# --------------------------------------------------------------- 4. Limpieza (deja PostgreSQL arriba)
Get-CimInstance Win32_Process | Where-Object {
    $_.ProcessId -ne $PID -and ($_.CommandLine -like '*bfish_vision*' -or $_.CommandLine -like '*manage.py runserver*')
} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Write-Host "CP-01 terminado. Evidencia en $Ev"
Stop-Transcript | Out-Null
