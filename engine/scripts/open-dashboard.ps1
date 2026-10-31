param([int]$Port = 5680, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
if ($Port -lt 1 -or $Port -gt 65535) { throw 'Puerto no valido.' }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw 'Instala Node.js 24 o posterior y vuelve a abrir el panel.' }
$major = & node -p "process.versions.node.split('.')[0]"
if ($LASTEXITCODE -ne 0 -or [int]$major -lt 24) { throw 'El panel requiere Node.js 24 o posterior (SQLite integrado).' }
$scriptFile = Join-Path (Split-Path $PSScriptRoot) 'dashboard\server.js'
$url = "http://127.0.0.1:$Port"
$health = $null
try { $health = Invoke-RestMethod "$url/api/health" -TimeoutSec 2 } catch [System.Net.WebException] { }
if ($health -and $health.application -ne 'software-factory-local') { throw "El puerto $Port pertenece a otra aplicacion. No se abrira automaticamente." }
if (-not $health) {
    $connection = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($connection) { throw "El puerto $Port esta ocupado. Cierra la otra aplicacion o usa -Port con otro puerto." }
    $oldPort = $env:FACTORY_PORT
    try {
        $env:FACTORY_PORT = [string]$Port
        $child = Start-Process node -ArgumentList "`"$scriptFile`"" -PassThru
    } finally { $env:FACTORY_PORT = $oldPort }
    $until = (Get-Date).AddSeconds(15)
    while ((Get-Date) -lt $until) {
        if ($child.HasExited) { throw 'El servidor no pudo arrancar. Revisa el error en su ventana.' }
        try { $health = Invoke-RestMethod "$url/api/health" -TimeoutSec 1 } catch [System.Net.WebException] { }
        if ($health -and $health.application -eq 'software-factory-local') { break }
        Start-Sleep -Milliseconds 250
    }
    if (-not $health -or $health.application -ne 'software-factory-local') {
        if (-not $child.HasExited) { Stop-Process -Id $child.Id }
        throw 'El servidor no respondio a tiempo; se ha detenido el proceso iniciado por este lanzador.'
    }
}
Write-Host "Software Factory local: $url"
Write-Host 'Para parar el servidor, cierra su ventana o pulsa Ctrl+C en ella.'
if (-not $NoBrowser) { Start-Process $url }
