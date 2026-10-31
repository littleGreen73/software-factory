# Pruebas de la publicación en GitHub (publish.ps1): simulación, PR apilados, Closes de la issue y garantías. Usa un remoto git local y un gh falso: no toca GitHub.
# Uso: powershell -NoProfile -File engine\tests\publish.tests.ps1 [-TempRoot <carpeta>]
param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')
$pub = Join-Path (Split-Path $PSScriptRoot) 'scripts\publish.ps1'

function New-FakeGh($d) {
    $fake = Join-Path $d ("fake-gh-" + [guid]::NewGuid().ToString('N') + '.ps1'); $log = Join-Path $d 'gh-log.txt'
    Set-Content $fake @"
`$all = `$args -join ' '
Add-Content '$log' `$all
if (`$args[0] -eq 'pr' -and `$args[1] -eq 'list') { '[]'; exit 0 }
if (`$args[0] -eq 'issue') { '[{"number":12,"title":"[T-9] Algo"}]'; exit 0 }
if (`$args[0] -eq 'pr' -and `$args[1] -eq 'create') {
    `$i = [array]::IndexOf(`$args, '--body-file'); Add-Content '$log' ('BODY: ' + ((Get-Content `$args[`$i + 1] -Raw) -replace "`r?`n", ' | '))
    'https://github.com/test/repo/pull/' + (Get-Random -Minimum 10 -Maximum 99); exit 0
}
exit 0
"@ -Encoding UTF8
    return $fake
}
function Prep($name) {
    $d = New-Case $name 'src\ok.js' 'export const a = 1;'
    $t = Join-Path $d 'target'
    $g = { git -C $t -c user.name=t -c user.email=t@t @args 2>&1 | Out-Null }.GetNewClosure()
    $bare = Join-Path $d 'remote.git'; git init -q --bare $bare
    & $g remote add origin $bare; & $g push -q origin main
    # la tarea queda hecha por la factory: sale de pending y entra en done
    $q = Join-Path $d 'vault\03_Arquitectura_y_Codigo\tasks'
    New-Item -ItemType Directory -Force (Join-Path $q 'done') | Out-Null
    Set-Content (Join-Path $q 'done\T-9-x.md') "---`nid: T-9`ntitulo: `"Tarea de prueba`"`nspec: SPEC-001`nestado: pendiente`n---`ncuerpo" -Encoding UTF8
    Remove-Item (Join-Path $q 'pending\T-9-x.md') -ErrorAction SilentlyContinue
    return [pscustomobject]@{ D = $d; T = $t; G = $g; Bare = $bare; Done = (Join-Path $q 'done') }
}
function Run-Pub($c, [switch]$Publicar) {
    $env:FACTORY_GH_BIN = New-FakeGh $c.D; $env:FACTORY_PUBLISH_ANY_REMOTE = '1'
    try { if ($Publicar) { (& $pub -Project $c.D -Publicar 6>&1 | Out-String) } else { (& $pub -Project $c.D 6>&1 | Out-String) } }
    finally { Remove-Item Env:\FACTORY_GH_BIN, Env:\FACTORY_PUBLISH_ANY_REMOTE -ErrorAction SilentlyContinue }
}

Write-Host 'Simulación: cuenta lo que haría y no escribe nada'
$c = Prep 'pub1'
$o = Run-Pub $c
Check 'dice que es una simulación' ($o -match 'SIMULACI')
Check 'anuncia T-9 sobre main y con Closes #12' ($o -match 'Se publicaría T-9' -and $o -match 'sobre main' -and $o -match 'Closes #12')
Check 'no empuja ninguna rama' (-not [bool](git --git-dir=$($c.Bare) branch --list 'factory/*'))
Check 'no abre ningún PR' (-not ((Get-Content (Join-Path $c.D 'gh-log.txt') -Raw -ErrorAction SilentlyContinue) -match 'pr create'))

Write-Host 'Publicar: empuja la rama y abre un PR en borrador con Closes'
$o = Run-Pub $c -Publicar
Check 'la rama llegó al remoto' ([bool](git --git-dir=$($c.Bare) branch --list 'factory/T-9'))
Check 'abre el PR en borrador sobre main' ((Get-Content (Join-Path $c.D 'gh-log.txt') -Raw) -match 'pr create.*--draft.*--base main.*--head factory/T-9')
Check 'el cuerpo lleva Closes #12 y el aviso de revisión humana' ((Get-Content (Join-Path $c.D 'gh-log.txt') -Raw) -match 'BODY:.*Closes #12' -and (Get-Content (Join-Path $c.D 'gh-log.txt') -Raw) -match 'revisi')
Check 'la salida da la URL del PR' ($o -match 'PR T-9 → https://github.com/test/repo/pull/')
Check 'main del remoto no se tocó' ((git --git-dir=$($c.Bare) rev-parse main) -eq (git -C $c.T rev-parse origin/main))

Write-Host 'PR apilados: la segunda tarea se basa en la primera'
$foreign = Prep 'pub-foreign'
Add-Content (Join-Path $foreign.Done 'T-9-x.md') "`nissue: https://github.com/another/project/issues/42"
$foreignOutput = Run-Pub $foreign -Publicar
$foreignLog = Get-Content (Join-Path $foreign.D 'gh-log.txt') -Raw
Check 'issue externa usa referencia cualificada' ($foreignLog -match 'Closes another/project#42' -and $foreignLog -notmatch 'Closes #42')
Check 'referencia externa aparece en resultado' ($foreignOutput -match 'Closes another/project#42')
$c = Prep 'pub2'
& $c.G checkout -q -b factory/T-10 factory/T-9
Set-Content (Join-Path $c.T 'otro.txt') 'x'; & $c.G add -A; & $c.G commit -q -m 'cambio 2'; & $c.G checkout -q main
Set-Content (Join-Path $c.Done 'T-10-y.md') "---`nid: T-10`ntitulo: `"Segunda`"`n---`nx" -Encoding UTF8
$o = Run-Pub $c -Publicar
$log = Get-Content (Join-Path $c.D 'gh-log.txt') -Raw
Check 'T-9 sobre main' ($log -match '--base main --head factory/T-9')
Check 'T-10 sobre factory/T-9' ($log -match '--base factory/T-9 --head factory/T-10')

Write-Host 'Garantías: lo hecho a mano y lo que ya tiene PR no se publica; solo GitHub'
$c = Prep 'pub3'
Set-Content (Join-Path $c.Done 'T-8-manual.md') "---`nid: T-8`ncierre: manual`n---`nx" -Encoding UTF8
$o = Run-Pub $c
Check 'T-8 (hecha a mano) ni se menciona' ($o -notmatch 'T-8')
$fake = Join-Path $c.D 'fake-gh2.ps1'
Set-Content $fake "if (`$args[0] -eq 'pr' -and `$args[1] -eq 'list') { '[{`"number`":7,`"url`":`"https://github.com/t/r/pull/7`",`"state`":`"OPEN`"}]'; exit 0 }; exit 0" -Encoding UTF8
$env:FACTORY_GH_BIN = $fake; $env:FACTORY_PUBLISH_ANY_REMOTE = '1'
try { $o = (& $pub -Project $c.D -Publicar 6>&1 | Out-String) } finally { Remove-Item Env:\FACTORY_GH_BIN, Env:\FACTORY_PUBLISH_ANY_REMOTE -ErrorAction SilentlyContinue }
Check 'omite la que ya tiene PR (#7)' ($o -match 'Omitida T-9: ya tiene el PR #7')
Check 'y no empuja su rama' (-not [bool](git --git-dir=$($c.Bare) branch --list 'factory/T-9'))
$env:FACTORY_GH_BIN = (New-FakeGh $c.D)
$err = $null; try { & $pub -Project $c.D -Publicar 6>&1 | Out-Null } catch { $err = $_.Exception.Message } finally { Remove-Item Env:\FACTORY_GH_BIN -ErrorAction SilentlyContinue }
Check 'un remoto que no es GitHub se rechaza con el comando para arreglarlo' ($err -match 'no es GitHub' -and $err -match 'remote set-url')

Write-Host 'AutoMergeBajo: riesgo bajo -> PR listo + auto-merge; riesgo alto o interruptor apagado -> borrador'
function Run-Auto($name, $riesgo, [bool]$activo) {
    $c = Prep $name
    if ($activo) { (Get-Content (Join-Path $c.D 'factory.psd1') -Raw) -replace 'AutoMergeBajo\s*=\s*\$false', 'AutoMergeBajo = $true' | Set-Content (Join-Path $c.D 'factory.psd1') -Encoding UTF8 }
    Add-Content (Join-Path $c.D 'vault\03_Arquitectura_y_Codigo\BITACORA.md') "`n#### [2026-10-30] - T-9`n- Spec: [[S]] · Rama: factory/T-9 · Revisión: OK en 1 vuelta(s) · Riesgo: $riesgo → merge`n" -Encoding UTF8
    $o = Run-Pub $c -Publicar
    return [pscustomobject]@{ Out = $o; Log = (Get-Content (Join-Path $c.D 'gh-log.txt') -Raw) }
}
$r = Run-Auto 'pub4' 'bajo' $true
Check 'bajo + activo: PR sin --draft' ($r.Log -match 'pr create' -and $r.Log -notmatch '--draft')
Check 'bajo + activo: activa el auto-merge squash' ($r.Log -match 'pr merge .* --auto --squash' -and $r.Out -match 'Auto-merge activado en T-9')
$r = Run-Auto 'pub5' 'alto' $true
Check 'alto + activo: sigue en borrador y sin auto-merge' ($r.Log -match 'pr create.*--draft' -and $r.Log -notmatch 'pr merge')
$r = Run-Auto 'pub6' 'bajo' $false
Check 'bajo + apagado (por defecto): borrador y sin auto-merge' ($r.Log -match 'pr create.*--draft' -and $r.Log -notmatch 'pr merge')

if ($fail) { Write-Host "`n$fail comprobación(es) fallida(s)"; exit 1 } else { Write-Host "`nTodo OK" }
