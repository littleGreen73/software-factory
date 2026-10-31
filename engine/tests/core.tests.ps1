# Pruebas del núcleo del motor: cola, prompts versionados, registro de versión/modelo, gate y cierre. No llama a claude.
# Uso: powershell -NoProfile -File engine\tests\core.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')
$engineVersionFile = Join-Path (Split-Path $PSScriptRoot) 'VERSION'
$engineVersion = (Get-Content $engineVersionFile -Raw -Encoding UTF8).Trim()

function Get-Status($d) { Run-Stage $d 'status' $null }
function Set-TestCmd($d, $cmd) {
    (Get-Content (Join-Path $d 'factory.psd1') -Raw) -replace "TestCmd\s*= '[^']*'", "TestCmd = '$cmd'" | Set-Content (Join-Path $d 'factory.psd1') -Encoding UTF8
}
function Set-StateRound($d, $n) {
    $f = Join-Path $d '.factory\state.json'
    $st = Get-Content $f -Raw -Encoding UTF8 | ConvertFrom-Json; $st.round = $n
    $st | ConvertTo-Json | Set-Content $f -Encoding UTF8
}

Write-Host 'Prompts base del motor: versionados y con la sección de seguridad'
$promptDir = Join-Path (Split-Path $PSScriptRoot) 'prompts'
foreach ($a in 'spec_writer', 'builder', 'reviewer') {
    $txt = Get-Content (Join-Path $promptDir "$a.md") -Raw -Encoding UTF8
    Check "$a lleva prompt-version" ($txt -match '(?m)^<!--\s*prompt-version:\s*\d+\.\d+\.\d+\s*-->')
    Check "$a lleva la sección de seguridad" ($txt -match 'Seguridad \(obligatorio\)')
}

Write-Host 'Prompt resuelto: base + ajuste del proyecto (solo añade)'
$d = New-Case 'prompt' 'src\ok.js' 'export const a = 1;'
$base = Run-Stage $d 'prompt' $null -Raw -Agent 'reviewer'
Check 'cabecera con versión y hash' ($base -match 'version=\d+\.\d+\.\d+ hash=[0-9a-f]{8} override=False')
Check 'el marcador de versión no llega al agente' ($base -notmatch 'prompt-version:')
$hashBase = [regex]::Match($base, 'hash=([0-9a-f]{8})').Groups[1].Value
New-Item -ItemType Directory -Force (Join-Path $d 'vault\prompts') | Out-Null
Set-Content (Join-Path $d 'vault\prompts\reviewer.override.md') 'AJUSTE-XYZ: revisa también la accesibilidad.' -Encoding UTF8
$ov = Run-Stage $d 'prompt' $null -Raw -Agent 'reviewer'
Check 'override detectado' ($ov -match 'override=True')
Check 'incluye el ajuste del proyecto' ($ov -match 'AJUSTE-XYZ')
Check 'conserva las reglas base (seguridad)' ($ov -match 'Seguridad \(obligatorio\)')
Check 'el hash cambia con el ajuste' ($ov -notmatch "hash=$hashBase")

Write-Host 'Registro de versión de prompt y modelo en el estado'
$d = New-Case 'meta' 'src\ok.js' 'export const a = 1;'
Run-Stage $d 'review' | Out-Null
$st = Get-Status $d
Check 'agents.reviewer = versión, hash y modelo' ($st.agents.reviewer -match '^v\d+\.\d+\.\d+ #[0-9a-f]{8} · claude-sonnet-5-5$')
Check 'la ejecución registra la versión del motor' ($st.engineVersion -eq $engineVersion)

Write-Host 'Cola: orden, plantilla ignorada, riesgo y cola vacía'
$d = New-Case 'cola' 'src\ok.js' 'export const a = 1;'
Remove-Item (Join-Path $d '.factory\state.json')
$pend = Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending'
Set-Content (Join-Path $pend '_plantilla.md') "---`nid: PLANTILLA`n---" -Encoding UTF8
Set-Content (Join-Path $pend 'T-2-b.md') "---`nid: T-2`nriesgo: alto`n---`nsegunda" -Encoding UTF8
Set-Content (Join-Path $pend 'T-1-a.md') "---`nid: T-1`nriesgo: bajo`n---`nprimera" -Encoding UTF8
$r = Run-Stage $d 'next' $null
Check 'toma T-1 primero' ($r.id -eq 'T-1')
Check 'ignora _plantilla' ($r.id -ne 'PLANTILLA')
Check 'nextStage = spec' ((Get-Status $d).nextStage -eq 'spec')
Remove-Item (Join-Path $d '.factory\state.json'); Remove-Item (Join-Path $pend 'T-1-a.md'), (Join-Path $pend 'T-9-x.md')
$r = Run-Stage $d 'next' $null
Check 'después T-2 con riesgo alto' ($r.id -eq 'T-2' -and $r.risk -eq 'alto')
Remove-Item (Join-Path $d '.factory\state.json'); Remove-Item (Join-Path $pend 'T-2-b.md')
$r = Run-Stage $d 'next' $null
Check 'cola vacía' ($r.empty -eq $true)

Write-Host 'Gate: tests en verde, en rojo, vueltas agotadas'
$d = New-Case 'gate' 'src\ok.js' 'export const a = 1;'
Set-TestCmd $d 'exit 0'
$r = Run-Stage $d 'gate' $null
Check 'verde: passed' ($r.passed -eq $true)
Check 'verde: nextStage = finish' ((Get-Status $d).nextStage -eq 'finish')
Set-TestCmd $d 'exit 1'
$r = Run-Stage $d 'gate' $null
Check 'rojo: passed = false' ($r.passed -eq $false)
Check 'rojo: vuelve a build' ((Get-Status $d).nextStage -eq 'build')
Set-StateRound $d 3
$r = Run-Stage $d 'gate' $null
Check 'rojo con vueltas agotadas: exhausted' ($r.exhausted -eq $true)
Check 'y pasa a block' ((Get-Status $d).nextStage -eq 'block')

Write-Host 'Gate: tests colgados -> timeout y se mata el proceso (márgenes amplios: aquí lanzar un proceso tarda segundos)'
$d = New-Case 'gatet' 'src\ok.js' 'export const a = 1;'
Set-TestCmd $d 'ping -n 150 127.0.0.1'
(Get-Content (Join-Path $d 'factory.psd1') -Raw) -replace 'GateTimeoutSec\s*= \d+', 'GateTimeoutSec = 15' | Set-Content (Join-Path $d 'factory.psd1') -Encoding UTF8
$sw = [Diagnostics.Stopwatch]::StartNew()
$r = Run-Stage $d 'gate' $null
$sw.Stop()
Check 'timeout = true y passed = false' ($r.timeout -eq $true -and $r.passed -eq $false)
Check "cortó mucho antes de que acabara el comando (< 100 s, tardó $([int]$sw.Elapsed.TotalSeconds) s)" ($sw.Elapsed.TotalSeconds -lt 100)
Start-Sleep 2
$vivos = @(Get-CimInstance Win32_Process -Filter "Name='PING.EXE'" | Where-Object { $_.CommandLine -match 'ping -n 150' })
Check 'no queda ningún ping huérfano' ($vivos.Count -eq 0)
$vivos | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

Write-Host 'Build con la salida redirigida (2>&1): git escribe en stderr y no debe abortar (fallo hallado por la regresión)'
$d = New-Case 'wt' 'src\ok.js' 'export const a = 1;'
git -C (Join-Path $d 'target') worktree remove (Join-Path $d 'work\T-9') --force 2>&1 | Out-Null
$env:FACTORY_AGENT_STUB = "FICHEROS: src/ok.js`nRESULTADO: LISTO"
try { $o = & $factory -Project $d -Stage build 2>&1 } finally { Remove-Item Env:\FACTORY_AGENT_STUB -ErrorAction SilentlyContinue }
$errs = @($o | Where-Object { $_ -is [System.Management.Automation.ErrorRecord] })
Check 'ningún ErrorRecord' ($errs.Count -eq 0)
Check 'el worktree se recreó' (Test-Path (Join-Path $d 'work\T-9'))
Check 'build devuelve ready' ((($o | Where-Object { $_ -is [string] }) -join '' | ConvertFrom-Json).ready -eq $true)

Write-Host 'Cierre con riesgo bajo: merge, bitácora con versiones, estado limpio'
$d = New-Case 'fin' 'src\ok.js' 'export const a = 1;'
Run-Stage $d 'review' | Out-Null
$r = Run-Stage $d 'finish' $null
Check 'result = merge' ($r.result -eq 'merge')
Check 'el merge llegó a main' ([bool](git -C (Join-Path $d 'target') log main --oneline --grep 'factory: T-9'))
Check 'tarea en done' (Test-Path (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\done\T-9-x.md'))
Check 'bitácora anota versión del motor y agentes' ((Get-Content (Join-Path $d 'vault\03_Arquitectura_y_Codigo\BITACORA.md') -Raw -Encoding UTF8) -match "Motor: v$([regex]::Escape($engineVersion)).*Agentes: reviewer v\d")
Check 'estado limpio' ((Get-Status $d).none -eq $true)

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
