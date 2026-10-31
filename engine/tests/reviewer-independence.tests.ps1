# Independencia del revisor (idea de Foreman): el prompt del reviewer y del verifier no contiene nada escrito por el builder
# (salida, razonamiento, mensajes de commit, logs) ni el feedback previo; solo tarea, spec, contexto, diff real y estado de tests del motor.
# No llama a la IA (stubs) y captura el prompt con FACTORY_PROMPT_CAPTURE.
# Uso: powershell -NoProfile -File engine\tests\reviewer-independence.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')

Write-Host 'Independencia 1: el reviewer no recibe texto del builder'
$d = New-Case 'ind' 'src\ok.js' 'export const valorRevisado = 1;'
$cap = Join-Path $d 'captura'
$wt = Join-Path $d 'work\T-9'
$logs = Join-Path $d '.factory\logs'
New-Item -ItemType Directory -Force $logs | Out-Null
Set-Content (Join-Path $wt 'src\otro.js') 'export const b = 2;'
git -C $wt add -A | Out-Null
git -C $wt -c user.name=b -c user.email=b@b commit -q -m 'MARCA-COMMIT-BUILDER: he comprobado todo y los tests pasan' | Out-Null
Set-Content (Join-Path $logs 'T-9-feedback.txt') 'MARCA-FEEDBACK-PREVIO: falta un test'
Set-Content (Join-Path $logs 'T-9-tests.log') 'MARCA-LOG-TESTS'
(Get-Content (Join-Path $d 'factory.psd1') -Raw) -replace 'VerifyFindings = \$false', 'VerifyFindings = $true' | Set-Content (Join-Path $d 'factory.psd1') -Encoding UTF8
$env:FACTORY_PROMPT_CAPTURE = $cap
try {
    $b = Run-Stage $d 'build' "MARCA-RAZONAMIENTO-BUILDER: resumen de lo que hice`nFICHEROS: src/ok.js, src/otro.js`nRESULTADO: LISTO"
    Check 'el builder termina' ($b.ready -eq $true)
    $env:FACTORY_AGENT_STUB_VERIFIER = "H1: CONFIRMADO | sí`nVERIFICACION: HECHA"
    $r = Run-Stage $d 'review' "HALLAZGO: blocker | 95 | src/ok.js:1 | Falta validar | sin test | añadir test`nVEREDICTO: FALLOS`nRIESGO: bajo"
} finally { Remove-Item Env:\FACTORY_PROMPT_CAPTURE, Env:\FACTORY_AGENT_STUB_VERIFIER -ErrorAction SilentlyContinue }
$bp = Get-Content (Join-Path $cap 'builder.txt') -Raw -Encoding UTF8
Check 'el feedback previo sí va al builder' ($bp -match 'MARCA-FEEDBACK-PREVIO')
foreach ($ag in 'reviewer', 'verifier') {
    $p = Get-Content (Join-Path $cap "$ag.txt") -Raw -Encoding UTF8
    foreach ($m in 'MARCA-RAZONAMIENTO-BUILDER', 'MARCA-COMMIT-BUILDER', 'MARCA-FEEDBACK-PREVIO', 'MARCA-LOG-TESTS') {
        Check "$ag sin $m" ($p -notmatch $m)
    }
    Check "$ag con la spec aprobada" ($p -match '=== SPEC \(aprobada\) ===' -and $p -match '# spec')
    Check "$ag con el diff real" ($p -match '=== DIFF REAL' -and $p -match 'valorRevisado' -and $p -match 'otro\.js')
    Check "$ag con el estado de tests del motor" ($p -match '=== RESULTADOS DE TESTS \(motor\) ===')
    Check "$ag sin git log en sus herramientas" (($p -split "`n")[0] -notmatch 'git log')
}
Check 'el feedback nuevo vuelve al builder' ((Get-Content (Join-Path $logs 'T-9-feedback.txt') -Raw -Encoding UTF8) -match 'Falta validar')

Write-Host 'Independencia 2: el diff se recorta con MaxDiffChars'
$d = New-Case 'ind2' 'src\grande.js' ('x' * 5000)
([regex]'@\{').Replace((Get-Content (Join-Path $d 'factory.psd1') -Raw), "@{`r`n    MaxDiffChars = 1000", 1) | Set-Content (Join-Path $d 'factory.psd1') -Encoding UTF8
$cap = Join-Path $d 'captura'
$env:FACTORY_PROMPT_CAPTURE = $cap
try { $r = Run-Stage $d 'review' } finally { Remove-Item Env:\FACTORY_PROMPT_CAPTURE }
$p = Get-Content (Join-Path $cap 'reviewer.txt') -Raw -Encoding UTF8
Check 'diff recortado' ($p -match 'diff recortado por tamaño' -and $p -notmatch ('x' * 2000))

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }