<#
Abre al oftalmólogo la aplicación de revisión con un túnel temporal de Cloudflare (ADR-0011).
Queda abierta mientras esta ventana siga trabajando. Se cierra con Ctrl+C.

Uso: .\infrastructure\publicar-revision.ps1 -Correo medico@ejemplo.com
     .\infrastructure\publicar-revision.ps1 -Cerrar     # si la ventana se cerró sin Ctrl+C
#>
param([string[]]$Correo, [switch]$Cerrar)

$ErrorActionPreference = "Stop"
$Tunel = "medic-ia-tunel"
# Versión fija: 2026.12.2, imagen oficial.
$Imagen = "cloudflare/cloudflared@sha256:1984c699f48667554b8249e4f4953bf3d217ec20a9f6974a3770fb79712087e4"
Set-Location (Split-Path $PSScriptRoot)

function Test-Docker {
    # Windows PowerShell toma como error cualquier aviso de un programa si se interrumpe ante errores.
    param([string[]]$Argumentos)
    $ErrorActionPreference = "Continue"
    docker @Argumentos 2>$null | Out-Null
    $LASTEXITCODE -eq 0
}

function Get-Registro {
    $ErrorActionPreference = "Continue"
    (docker logs $Tunel 2>&1 | ForEach-Object { "$_" }) -join "`n"
}

function Save-Respuestas {
    # Con cmd: según la versión, PowerShell guardaría el archivo en UTF-16.
    $destino = "reports\revision\respuestas.json"
    cmd /c "docker compose exec -T revision python -m app.revision.exportar > $destino.tmp 2>nul"
    if ($LASTEXITCODE -eq 0) { Move-Item -Force "$destino.tmp" $destino; return $true }
    Write-Host "No se pudieron copiar las respuestas. Siguen guardadas en Docker." -ForegroundColor Yellow
    $false
}

if ($Cerrar) {
    if (Test-Docker "stop", $Tunel) { "Túnel cerrado." } else { "No había ningún túnel abierto." }
    if (Save-Respuestas) { "Respuestas copiadas en reports\revision\respuestas.json" }
    return
}

$Correo = @($Correo | ForEach-Object { "$_".Split(",") } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
if (-not $Correo) { throw "Falta el correo del oftalmólogo: -Correo medico@ejemplo.com" }
foreach ($c in $Correo) {
    # Sin comodines: '*@gmail.com' dejaría pasar a cualquiera.
    if ($c -notmatch '^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$') { throw "El correo '$c' no es válido." }
}
if (-not (Test-Docker "info")) { throw "Docker no responde. Abrí Docker Desktop y probá de nuevo." }
if (-not (Test-Path "reports\revision\contenido.json")) { throw "Falta reports\revision\contenido.json (docs\operations\revision-en-linea.md, paso 1)." }
if (-not (Test-Docker "image", "inspect", $Imagen)) { throw "Falta descargar el programa del túnel (30 MB): docker pull $Imagen" }
if (Test-Docker "inspect", $Tunel) { throw "Ya hay un túnel abierto. Cerralo primero con -Cerrar." }

if (-not (Test-Docker "compose", "--profile", "revision", "up", "-d", "revision", "puente")) { throw "No se pudo encender la aplicación de revisión." }
$lista = $false
foreach ($i in 1..30) {
    try { $lista = (Invoke-RestMethod "http://127.0.0.1:8090/salud" -TimeoutSec 2).ok } catch { }
    if ($lista) { break }
    Start-Sleep 1
}
if (-not $lista) { throw "La aplicación de revisión no respondió." }

Add-Type -Namespace MedicIA -Name Energia -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint estado);'
$permisos = @($Correo | ForEach-Object { "--allowed-mail", $_ })
try {
    # Solo ve la red de la revisión: no llega a la base, a los libros ni a la IA.
    $opciones = @("run", "-d", "--rm", "--pull", "never", "--name", $Tunel, "--network", "medic-ia_revision",
        "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true", "--memory", "256m", $Imagen,
        "tunnel", "--no-autoupdate", "--url", "http://revision:8090") + $permisos
    if (-not (Test-Docker $opciones)) { throw "No se pudo abrir el túnel." }
    $url = $null
    foreach ($i in 1..60) {
        if ((Get-Registro) -match 'https://[a-z0-9]+(-[a-z0-9]+)+\.trycloudflare\.com') { $url = $Matches[0]; break }
        if (-not (Test-Docker "inspect", $Tunel)) { break }
        Start-Sleep 1
    }
    if (-not $url) { throw "Cloudflare no entregó una dirección. Probá de nuevo en unos minutos." }

    # Desde afuera y sin el código del correo, la aplicación no debe responder.
    $comprobado = $false
    foreach ($i in 1..20) {
        try {
            $r = Invoke-WebRequest "$url/salud" -UseBasicParsing -TimeoutSec 5
            if ($r.Content -match '"ok"\s*:\s*true') { throw [System.Security.SecurityException] "El túnel no pide el código por correo. Lo cerré." }
            $comprobado = $true
        } catch [System.Security.SecurityException] { throw } catch {
            # 401 o 403 también es una puerta cerrada; un 5xx o un fallo de red no prueba nada.
            $codigo = if ($_.Exception.PSObject.Properties["Response"] -and $_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { 0 }
            $comprobado = $codigo -in 401, 403
        }
        if ($comprobado) { break }
        Start-Sleep 3
    }

    Write-Host "`nDirección para el oftalmólogo: $url" -ForegroundColor Green
    Write-Host "Entra con un código que recibe en: $($Correo -join ', '). Después, con la clave que le diste."
    if (-not $comprobado) { Write-Host "No pude comprobar que pida el código. Abrila vos en una ventana privada ANTES de enviarla: debe pedir un correo." -ForegroundColor Yellow }
    Write-Host "Dejá esta ventana abierta, la PC enchufada y la tapa abierta. Para cerrar: Ctrl+C.`n"
    # Evita la suspensión por inactividad sin cambiar la configuración de Windows. No evita la tapa ni el botón.
    [void][MedicIA.Energia]::SetThreadExecutionState([uint32]2147483649)

    $copia = Get-Date
    while (Test-Docker "inspect", $Tunel) {
        Start-Sleep 5
        if (((Get-Date) - $copia).TotalMinutes -ge 10) { [void](Save-Respuestas); $copia = Get-Date }
    }
    Write-Host "El túnel se cortó. Al abrirlo de nuevo, la dirección será otra." -ForegroundColor Yellow
} finally {
    [void][MedicIA.Energia]::SetThreadExecutionState([uint32]2147483648)
    [void](Test-Docker "stop", $Tunel)
    if (Save-Respuestas) { Write-Host "Túnel cerrado. Respuestas copiadas en reports\revision\respuestas.json" }
}
