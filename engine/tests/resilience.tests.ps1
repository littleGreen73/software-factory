# Pruebas de recuperación de fallos: cuota, sesión, tiempo máximo, reanudación y bloqueo. No llama a claude real.
# Uso: powershell -NoProfile -File engine\tests\resilience.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')

function Get-Status($d) { Run-Stage $d 'status' $null }

Write-Host 'Cuota agotada -> pausa sin gastar vuelta'
$d = New-Case 'cuota' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'review' 'Claude usage limit reached. Your limit will reset at 3pm.'
Check 'paused = true' ($r.paused -eq $true)
Check 'reason = cuota' ($r.reason -eq 'cuota')
$st = Get-Status $d
Check 'status = pausada' ($st.status -eq 'pausada')
Check 'nextStage = review (se repite esa etapa)' ($st.nextStage -eq 'review')
Check 'la vuelta no se gasta (round = 1)' ($st.round -eq 1)

Write-Host 'Reanudar tras la pausa'
$r = Run-Stage $d 'review' "VEREDICTO: OK`nRIESGO: bajo"
Check 'review ok tras reanudar' ($r.ok -eq $true)
$st = Get-Status $d
Check 'status vuelve a en curso' ($st.status -eq 'en curso')
Check 'nextStage = gate' ($st.nextStage -eq 'gate')

Write-Host 'Sesión caducada -> pausa por auth'
$d = New-Case 'auth' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'review' 'Not logged in. Please run /login'
Check 'reason = auth' ($r.reason -eq 'auth')

Write-Host 'Builder sin terminar: reintenta y al agotar vueltas bloquea'
$d = New-Case 'builder' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'build' 'No pude terminar.'
Check 'primera vuelta: ready false, no agotada' ($r.ready -eq $false -and $r.exhausted -eq $false)
Check 'nextStage = build (reintento)' ((Get-Status $d).nextStage -eq 'build')
$r = Run-Stage $d 'build' 'Sigo sin poder.'
Check 'segunda vuelta más: exhausted' ($r.exhausted -eq $true)
Check 'nextStage = block' ((Get-Status $d).nextStage -eq 'block')

Write-Host 'Bloqueo: la tarea sale de la cola y el estado se limpia'
$task = (Get-Status $d).task
Run-Stage $d 'block' $null | Out-Null
Check 'tarea movida a tasks/blocked' (Test-Path (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\blocked\T-9-x.md'))
Check 'ya no está en pending' (-not (Test-Path $task))
Check 'estado limpio' ((Get-Status $d).none -eq $true)
Check 'nota en revisar/ con el motivo' ((Get-ChildItem (Join-Path $d 'vault\revisar') -Filter *-bloqueada.md | Get-Content -Raw) -match 'builder no terminó')

Write-Host 'Tiempo máximo: un agente colgado se mata y la tarea queda interrumpida'
$d = New-Case 'timeout' 'src\ok.js' 'export const a = 1;'
(Get-Content (Join-Path $d 'factory.psd1') -Raw) -replace 'AgentTimeoutSec = \d+', 'AgentTimeoutSec = 3' | Set-Content (Join-Path $d 'factory.psd1') -Encoding UTF8
New-Item -ItemType Directory -Force (Join-Path $d 'vault\prompts') | Out-Null
Set-Content (Join-Path (Join-Path $d 'vault\prompts') 'reviewer.md') '# reviewer de prueba' -Encoding UTF8
$slow = Join-Path $d 'slow.cmd'
Set-Content $slow "@echo off`r`nping -n 40 127.0.0.1 >nul" -Encoding ASCII
$env:FACTORY_CLAUDE_BIN = $slow
try {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $r = Run-Stage $d 'review' $null
    $sw.Stop()
} finally { Remove-Item Env:\FACTORY_CLAUDE_BIN -ErrorAction SilentlyContinue }
Check 'paused por timeout' ($r.paused -eq $true -and $r.reason -eq 'timeout')
Check 'status = interrumpida' ((Get-Status $d).status -eq 'interrumpida')
Check "cortó a tiempo (< 30 s, tardó $([int]$sw.Elapsed.TotalSeconds) s)" ($sw.Elapsed.TotalSeconds -lt 30)

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
