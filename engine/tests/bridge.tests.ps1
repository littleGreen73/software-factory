# Pruebas del puente Diseño → Desarrollo: una tarea con `spec: SPEC-NNN` usa la spec aprobada o espera. No llama a claude.
# Uso: powershell -NoProfile -File engine\tests\bridge.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')

function Get-Status($d) { Run-Stage $d 'status' $null }
function New-Queue($name) {
    $d = New-Case $name 'src\ok.js' 'export const a = 1;'
    Remove-Item (Join-Path $d '.factory\state.json')
    $pend = Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending'
    Remove-Item (Join-Path $pend 'T-9-x.md')
    return $d
}
function Add-Task($d, $file, $id, $spec) {
    $pend = Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending'
    $head = "---`nid: $id`nriesgo: bajo`n" + $(if ($spec) { "spec: $spec`n" } else { '' }) + "---`nTarea $id"
    Set-Content (Join-Path $pend $file) $head -Encoding UTF8
}
function Add-Spec($d, $num, $estado) {
    $specs = Join-Path $d 'vault\02_Requisitos_y_Consultoria\specs'
    Set-Content (Join-Path $specs "SPEC-$num-prueba.md") "# SPEC-$num · Prueba`n`n**Estado**: $estado`n" -Encoding UTF8
}

Write-Host 'Spec aprobada en Diseño: se salta el spec_writer'
$d = New-Queue 'br1'
Add-Task $d 'T-1-a.md' 'T-1' 'SPEC-007'
Add-Spec $d '007' 'Aprobada (01/01/2026)'
$r = Run-Stage $d 'next' $null
Check 'toma la tarea T-1' ($r.id -eq 'T-1')
Check 'devuelve la ruta de la spec' ($r.spec -eq '02_Requisitos_y_Consultoria/specs/SPEC-007-prueba.md')
$st = Get-Status $d
Check 'nextStage = build (sin spec_writer)' ($st.nextStage -eq 'build')
Check 'state.spec rellenado' ($st.spec -eq '02_Requisitos_y_Consultoria/specs/SPEC-007-prueba.md')
Check 'origen = diseño' ($st.specSource -eq 'diseño')

Write-Host 'Spec Implementada también vale'
$d = New-Queue 'br2'
Add-Task $d 'T-1-a.md' 'T-1' 'SPEC-008'
Add-Spec $d '008' 'Implementada'
Check 'se toma' ((Run-Stage $d 'next' $null).id -eq 'T-1')

Write-Host 'Spec en Borrador: la tarea espera y se toma la siguiente elegible'
$d = New-Queue 'br3'
Add-Task $d 'T-1-a.md' 'T-1' 'SPEC-009'
Add-Task $d 'T-2-b.md' 'T-2' $null
Add-Spec $d '009' 'Borrador'
$r = Run-Stage $d 'next' $null
Check 'salta T-1 y toma T-2' ($r.id -eq 'T-2')
Check 'T-2 sigue el camino normal (spec)' ((Get-Status $d).nextStage -eq 'spec')
Check 'T-1 no se bloquea: sigue en pending' (Test-Path (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending\T-1-a.md'))
Remove-Item (Join-Path $d '.factory\state.json'); Remove-Item (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending\T-2-b.md')
$r = Run-Stage $d 'next' $null
Check 'sin más tareas: cola vacía' ($r.empty -eq $true)
Check 'informa de T-1 esperando' (@($r.waiting) -contains 'T-1')

Write-Host 'La excepción urgente/hotfix no salta la aprobación de spec'
$file = Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending\T-1-a.md'
foreach ($flag in 'prioridad: urgente', 'tipo: hotfix') {
    Set-Content $file "---`nid: T-1`nspec: SPEC-009`n$flag`n---`nTarea rápida" -Encoding UTF8
    $r = Run-Stage $d 'next' $null
    Check "$flag sigue esperando la spec" ($r.empty -eq $true -and @($r.waiting) -contains 'T-1')
    Check "$flag no crea estado de ejecución" (-not (Test-Path (Join-Path $d '.factory\state.json')))
}

Write-Host 'Spec inexistente: espera'
$d = New-Queue 'br4'
Add-Task $d 'T-1-a.md' 'T-1' 'SPEC-050'
$r = Run-Stage $d 'next' $null
Check 'cola vacía con T-1 esperando' ($r.empty -eq $true -and @($r.waiting) -contains 'T-1')

Write-Host 'Tarea sin `spec:` (comportamiento de siempre)'
$d = New-Queue 'br5'
Add-Task $d 'T-1-a.md' 'T-1' $null
$r = Run-Stage $d 'next' $null
Check 'se toma y empieza por spec' ($r.id -eq 'T-1' -and (Get-Status $d).nextStage -eq 'spec')

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
