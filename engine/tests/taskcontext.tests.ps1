# Pruebas de dos garantías del motor: los agentes reciben el texto de la TAREA (no solo la spec) y una rama sin cambios no se da por buena.
# Usa un claude falso; no gasta cuota. Uso: powershell -NoProfile -File engine\tests\taskcontext.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')

function Get-Status($d) { Run-Stage $d 'status' $null }

Write-Host 'El builder y el reviewer reciben el texto de la tarea'
$d = New-Case 'taskctx' 'src\ok.js' 'export const a = 1;'
Set-Content (Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks\pending\T-9-x.md') "---`nid: T-9`n---`nMARCADOR-DE-TAREA-123 amplía el test" -Encoding UTF8
$cap = Join-Path $d 'captured.txt'
$bin = Join-Path $d 'fake.cmd'
Set-Content $bin "@echo off`r`nmore > `"$cap`"`r`necho RESULTADO: LISTO&echo VEREDICTO: OK&echo RIESGO: bajo" -Encoding ASCII
$env:FACTORY_CLAUDE_BIN = $bin
try {
    Run-Stage $d 'build' $null | Out-Null
    $b = Get-Content $cap -Raw -ErrorAction SilentlyContinue
    Check 'el builder ve MARCADOR-DE-TAREA-123' ($b -match 'MARCADOR-DE-TAREA-123')
    Check 'y también la spec' ($b -match '# spec')
    Remove-Item $cap -ErrorAction SilentlyContinue
    Run-Stage $d 'review' $null | Out-Null
    $r = Get-Content $cap -Raw -ErrorAction SilentlyContinue
    Check 'el reviewer ve MARCADOR-DE-TAREA-123' ($r -match 'MARCADOR-DE-TAREA-123')
} finally { Remove-Item Env:\FACTORY_CLAUDE_BIN -ErrorAction SilentlyContinue }

Write-Host 'Rama sin cambios: no se revisa, se bloquea con el motivo'
$d = New-Case 'vacia' 'a.txt' 'base'          # mismo contenido que la rama base: la rama factory/T-9 queda igual que main
$r = Run-Stage $d 'review' "VEREDICTO: OK`nRIESGO: bajo"
Check 'guard = sin-cambios y ok = false' ($r.ok -eq $false -and $r.guard -eq 'sin-cambios')
$st = Get-Status $d
Check 'nextStage = block' ($st.nextStage -eq 'block')
Check 'el motivo lo explica' ($st.blockReason -match 'sin ningún cambio')

Write-Host 'Rama con cambios: sigue su curso normal'
$d = New-Case 'conCambios' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'review' "VEREDICTO: OK`nRIESGO: bajo"
Check 'review ok' ($r.ok -eq $true)
Check 'nextStage = gate' ((Get-Status $d).nextStage -eq 'gate')

Write-Host 'Prompt de la bóveda (consola): llega con su texto y la indicación; no se lanza con tarea en curso ni con nombres raros'
$d = New-Case 'vp' 'src\ok.js' 'export const a = 1;'
Remove-Item (Join-Path $d '.factory\state.json')                       # sin tarea en curso
New-Item -ItemType Directory -Force (Join-Path $d 'vault\prompts') | Out-Null
Set-Content (Join-Path $d 'vault\prompts\status_update.md') 'TEXTO-DEL-PROMPT-777 actualiza el STATUS' -Encoding UTF8
Set-Content (Join-Path $d 'vault\prompts\x.override.md') 'ajuste' -Encoding UTF8
$cap = Join-Path $d 'captured.txt'
$bin = Join-Path $d 'fake.cmd'
Set-Content $bin "@echo off`r`nmore > `"$cap`"`r`necho Hecho: STATUS actualizado" -Encoding ASCII
$env:FACTORY_CLAUDE_BIN = $bin
try {
    $out = (& $factory -Project $d -Stage vaultprompt -Agent 'status_update.md' -Note 'sobre SPEC-004') -join "`n"
    $c = Get-Content $cap -Raw
    Check 'el agente recibe el texto del prompt' ($c -match 'TEXTO-DEL-PROMPT-777')
    Check 'y la indicación de la persona' ($c -match 'sobre SPEC-004')
    Check 'y sabe que el repo es de solo lectura' ($c -match 'solo lectura')
    Check 'la salida llega a la consola' ($out -match 'STATUS actualizado')
    $rechazado = { param($args2) try { & $factory -Project $d -Stage vaultprompt @args2 | Out-Null; $false } catch { $true } }
    Check 'rechaza rutas raras' (& $rechazado @('-Agent', '..\x.md'))
    Check 'rechaza los ajustes de agentes' (& $rechazado @('-Agent', 'x.override.md'))
    Check 'rechaza un prompt que no existe' (& $rechazado @('-Agent', 'no_existe.md'))
    Set-Content (Join-Path $d '.factory\state.json') '{"id":"T-9","status":"en curso","nextStage":"build"}' -Encoding UTF8
    Check 'rechaza con una tarea en curso' (& $rechazado @('-Agent', 'status_update.md'))
} finally { Remove-Item Env:\FACTORY_CLAUDE_BIN -ErrorAction SilentlyContinue }

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
