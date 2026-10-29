# Pruebas de la guardia de seguridad del motor. No llama a claude (usa FACTORY_AGENT_STUB).
# Uso: powershell -NoProfile -File engine\tests\guard.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')

Write-Host 'Caso 1: secreto en el diff -> bloquea sin llamar al reviewer'
$d = New-Case 'secreto' 'cfg.js' 'const k = "sk-abcdefghijklmnopqrstuvwxyz123456";'
$r = Run-Stage $d 'review'
Check 'guard = secretos' ($r.guard -eq 'secretos')
Check 'exhausted = true' ($r.exhausted -eq $true)
Check 'ok = false' ($r.ok -eq $false)
$b = Run-Stage $d 'block'
Check 'nota en revisar/ con el motivo' ((Get-ChildItem (Join-Path $d 'vault\revisar') -Filter *-bloqueada.md | Get-Content -Raw) -match 'secreto')

Write-Host 'Caso 2: fichero protegido (.env) -> riesgo alto aunque el reviewer diga bajo'
$d = New-Case 'protegido' '.env' 'A=1'
$r = Run-Stage $d 'review'
Check 'guard = rutas-protegidas' ($r.guard -eq 'rutas-protegidas')
Check 'risk = alto' ($r.risk -eq 'alto')
$f = Run-Stage $d 'finish'
Check 'cierre = pr-pendiente (no merge)' ($f.result -eq 'pr-pendiente')
Check 'rama factory/T-9 conservada' ((git -C (Join-Path $d 'target') branch --list 'factory/T-9') -match 'T-9')

Write-Host 'Caso 3: cambio limpio -> riesgo bajo'
$d = New-Case 'limpio' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'review'
Check 'sin guardia' ([string]::IsNullOrEmpty($r.guard))
Check 'risk = bajo' ($r.risk -eq 'bajo')
Check 'ok = true' ($r.ok -eq $true)

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
