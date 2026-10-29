# Pruebas de la guardia de seguridad del motor. No llama a claude (usa FACTORY_AGENT_STUB).
# Uso: powershell -NoProfile -File engine\tests\guard.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
$factory = Join-Path (Split-Path $PSScriptRoot) 'scripts\factory.ps1'
$template = Join-Path (Split-Path (Split-Path $PSScriptRoot)) 'template\factory.psd1'
$fail = 0

function New-Case($name, $file, $content) {
    $d = Join-Path $TempRoot ("factory-test-{0}-{1}" -f $name, (Get-Random))
    foreach ($p in 'vault\02_Requisitos_y_Consultoria\specs', 'vault\03_Arquitectura_y_Codigo\tasks\pending', 'vault\03_Arquitectura_y_Codigo\tasks\done', 'vault\revisar', 'target', '.factory') {
        New-Item -ItemType Directory -Force (Join-Path $d $p) | Out-Null
    }
    Copy-Item $template $d
    Set-Content (Join-Path $d 'vault\02_Requisitos_y_Consultoria\specs\S.md') '# spec'
    Set-Content (Join-Path $d 'vault\02_Requisitos_y_Consultoria\PRINCIPIOS.md') '# principios'
    Set-Content (Join-Path $d 'vault\03_Arquitectura_y_Codigo\BITACORA.md') '# bitacora'
    Set-Content (Join-Path $d 'vault\log.md') '# log'
    $task = Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending\T-9-x.md'
    Set-Content $task 'tarea'
    $t = Join-Path $d 'target'
    $g = { git -C $t -c user.name=t -c user.email=t@t @args | Out-Null }
    & $g init -q -b main
    Set-Content (Join-Path $t 'a.txt') 'base'
    & $g add -A; & $g commit -q -m base
    & $g checkout -q -b factory/T-9
    $full = Join-Path $t $file
    New-Item -ItemType Directory -Force (Split-Path $full) | Out-Null
    Set-Content $full $content
    & $g add -A; & $g commit -q -m cambio
    [pscustomobject]@{ task = $task; id = 'T-9'; declaredRisk = 'bajo'; round = 1; spec = '02_Requisitos_y_Consultoria/specs/S.md'; worktree = $t } |
        ConvertTo-Json | Set-Content (Join-Path $d '.factory\state.json')
    return $d
}
function Run-Stage($dir, $stage) {
    $env:FACTORY_AGENT_STUB = "VEREDICTO: OK`nRIESGO: bajo"
    try { (& powershell -NoProfile -File $factory -Project $dir -Stage $stage) | ConvertFrom-Json } finally { Remove-Item Env:\FACTORY_AGENT_STUB }
}
function Check($label, $cond) {
    if ($cond) { Write-Host "  OK   $label" } else { Write-Host "  FALLA $label"; $script:fail++ }
}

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
