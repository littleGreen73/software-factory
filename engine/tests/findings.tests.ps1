# Pruebas del verificador de hallazgos del reviewer (idea adaptada de ericrisco/rsc-harness, MIT). No llama a la IA (stubs por agente).
# Uso: powershell -NoProfile -File engine\tests\findings.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')
function Read-Findings($d) { Get-Content (Join-Path $d '.factory\logs\T-9-hallazgos.json') -Raw -Encoding UTF8 | ConvertFrom-Json }
function Read-Feedback($d) { $f = Join-Path $d '.factory\logs\T-9-feedback.txt'; if (Test-Path $f) { Get-Content $f -Raw -Encoding UTF8 } else { '' } }
function Enable-Verifier($d) { Add-Content (Join-Path $d 'factory.psd1') '' ; (Get-Content (Join-Path $d 'factory.psd1') -Raw) -replace 'VerifyFindings = \$false', 'VerifyFindings = $true' | Set-Content (Join-Path $d 'factory.psd1') -Encoding UTF8 }

$blk = 'HALLAZGO: blocker | 95 | src/ok.js:1 | Falta validar la entrada | el escenario 2 no tiene test | añadir test y validación'
$nit = 'HALLAZGO: nit | 90 | src/ok.js:1 | Nombre poco claro | a | renombrar'

Write-Host 'Hallazgos 1: un blocker con evidencia devuelve la tarea al builder aunque el reviewer diga OK'
$d = New-Case 'h1' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'review' "$blk`nVEREDICTO: OK`nRIESGO: bajo"
Check 'ok = false' ($r.ok -eq $false)
Check 'resumen en la salida' ($r.hallazgos -match '1 reportados -> 1 unicos -> 1 confirmados')
$h = Read-Findings $d
Check 'json con 1 confirmado' ($h.confirmados -eq 1 -and $h.lista[0].estado -eq 'confirmado')
Check 'feedback con el hallazgo y su arreglo' ((Read-Feedback $d) -match 'Falta validar la entrada' -and (Read-Feedback $d) -match 'arreglo')
$st = Get-Content (Join-Path $d '.factory\state.json') -Raw | ConvertFrom-Json
Check 'resumen en el estado' ($st.hallazgos.confirmados -eq 1 -and $st.nextStage -eq 'build')

Write-Host 'Hallazgos 2: solo nits y should-fix no bloquean aunque el reviewer diga FALLOS'
$d = New-Case 'h2' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'review' "$nit`nHALLAZGO: should-fix | 85 | src/ok.js:2 | Mejor mensaje | b | cambiar texto`nVEREDICTO: FALLOS`nRIESGO: bajo"
Check 'ok = true' ($r.ok -eq $true)
Check 'sin feedback' (-not (Read-Feedback $d))
Check 'veredicto del reviewer registrado' ((Read-Findings $d).veredictoReviewer -eq 'FALLOS')

Write-Host 'Hallazgos 3: duplicados y blockers sin evidencia o con poca confianza'
$d = New-Case 'h3' 'src\ok.js' 'export const a = 1;'
$dup = $blk -replace 'Falta validar', 'falta  validar'
$low = 'HALLAZGO: blocker | 60 | src/b.js:3 | Posible carrera | quizá | revisar'
$noev = 'HALLAZGO: blocker | 90 | src/c.js:1 | Sin evidencia |  | revisar'
$r = Run-Stage $d 'review' "$blk`n$dup`n$low`n$noev`nVEREDICTO: FALLOS`nRIESGO: bajo"
$h = Read-Findings $d
Check '4 reportados -> 3 únicos' ($h.reportados -eq 4 -and $h.unicos -eq 3)
Check 'solo 1 confirmado' ($h.confirmados -eq 1)
Check 'los dudosos bajan a should-fix' (@($h.lista | Where-Object { $_.estado -eq 'sin-evidencia' -and $_.severidad -eq 'should-fix' }).Count -eq 2)

Write-Host 'Hallazgos 4: con VerifyFindings, el verificador refuta el blocker y la tarea pasa'
$d = New-Case 'h4' 'src\ok.js' 'export const a = 1;'
Enable-Verifier $d
$env:FACTORY_AGENT_STUB_VERIFIER = "H1: REFUTADO | el test existe en ok.test.js`nVERIFICACION: HECHA"
try { $r = Run-Stage $d 'review' "$blk`nVEREDICTO: FALLOS`nRIESGO: bajo" } finally { Remove-Item Env:\FACTORY_AGENT_STUB_VERIFIER }
$h = Read-Findings $d
Check 'ok = true' ($r.ok -eq $true)
Check '1 refutado, 0 confirmados, verificado' ($h.refutados -eq 1 -and $h.confirmados -eq 0 -and $h.verificado -eq $true)
Check 'motivo guardado' ($h.lista[0].motivo -match 'ok.test.js')
$st = Get-Content (Join-Path $d '.factory\state.json') -Raw | ConvertFrom-Json
Check 'versión del verificador registrada' ([string]$st.agents.verifier -match '^v1\.0\.0')

Write-Host 'Hallazgos 5: verificador sin formato -> se confirma (valor seguro)'
$d = New-Case 'h5' 'src\ok.js' 'export const a = 1;'
Enable-Verifier $d
$env:FACTORY_AGENT_STUB_VERIFIER = 'H1: REFUTADO | no lo veo'
try { $r = Run-Stage $d 'review' "$blk`nVEREDICTO: FALLOS`nRIESGO: bajo" } finally { Remove-Item Env:\FACTORY_AGENT_STUB_VERIFIER }
Check 'ok = false' ($r.ok -eq $false)
Check 'confirmado' ((Read-Findings $d).confirmados -eq 1)

Write-Host 'Hallazgos 6: formato antiguo sin HALLAZGO conserva el VEREDICTO y no deja json'
$d = New-Case 'h6' 'src\ok.js' 'export const a = 1;'
$r = Run-Stage $d 'review' "1. Falta un test`nVEREDICTO: FALLOS`nRIESGO: bajo"
Check 'ok = false' ($r.ok -eq $false)
Check 'feedback con la salida completa' ((Read-Feedback $d) -match 'Falta un test')
Check 'sin json de hallazgos' (-not (Test-Path (Join-Path $d '.factory\logs\T-9-hallazgos.json')))
Check 'sin resumen' (-not $r.hallazgos)

Write-Host 'Hallazgos 7: sin VerifyFindings no se llama al verificador'
$d = New-Case 'h7' 'src\ok.js' 'export const a = 1;'
$env:FACTORY_AGENT_STUB_VERIFIER = "H1: REFUTADO | x`nVERIFICACION: HECHA"
try { $r = Run-Stage $d 'review' "$blk`nVEREDICTO: FALLOS`nRIESGO: bajo" } finally { Remove-Item Env:\FACTORY_AGENT_STUB_VERIFIER }
Check 'ok = false y no verificado' ($r.ok -eq $false -and (Read-Findings $d).verificado -eq $false)

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }